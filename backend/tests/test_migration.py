import asyncio
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import numpy as np
import pytest
from fastapi import WebSocketDisconnect

from app.config import Settings
from app.database import SessionLocal
from app.models import Relay, RelayEvent
from app.services.camera_service import CameraService
from app.services.edge_inference_service import EdgeInferenceService, PendingFrame
from app.services.edge_protocol import FrameTransform, pack_frame, unpack_frame
from app.services.energy_service import EnergyService
from app.services.state import RuntimeState
from app.services.tracking_service import TrackingService


HELLO = {"type": "hello", "protocol": 1, "input_width": 288, "input_height": 160}
TOKEN = {"x-device-token": "test-device-only"}


def test_reset_preserves_relay_configuration_and_repeats(client):
    with SessionLocal.begin() as db:
        db.get(Relay, 2).rated_wattage = 51
    for _ in range(2):
        response = client.post("/api/zones/reset-default")
        assert response.status_code == 200
        assert [z["relay_ids"] for z in response.json()] == [[1], [2], [3]]
    assert client.get("/api/relays").json()[1]["rated_wattage"] == 51


def test_zone_limits_and_mapping_validation(client):
    payload = client.get("/api/zones").json()[0]
    for ids in [[1, 1], [4], [0], [5]]:
        assert client.post("/api/zones", json={**payload, "relay_ids": ids}).status_code == 422
    for i in range(4, 9):
        assert client.post("/api/zones", json=payload).json()["id"] == i
    assert client.post("/api/zones", json=payload).status_code == 409
    assert client.delete("/api/zones/5").status_code == 204
    assert client.post("/api/zones", json=payload).json()["id"] == 5


def test_settings_delivered_and_stop_survives_hello(client):
    assert client.post("/api/edge/sync-config").status_code == 503
    client.post("/api/detection/stop")
    with client.websocket_connect("/ws/edge", headers=TOKEN) as ws:
        ws.send_json(HELLO)
        assert ws.receive_json()["type"] == "hello_ack"
        config = ws.receive_json()
        assert config["zones"][0] == {"id": 1, "enabled": True, "relay_ids": [1], "auto_control_enabled": True}
        assert not client.get("/api/detection/status").json()["running"]
        assert client.put("/api/settings", json={"activation_delay_seconds": 4}).is_success
        changed = ws.receive_json()
        assert changed["revision"] == config["revision"] + 1
        assert changed["activation_delay_seconds"] == 4
        ws.send_json({"type": "metrics", "configuration_revision": 0})
        assert client.put("/api/detection/settings", json={"confidence": .7, "inference_interval_ms": 30}).is_success
        latest = ws.receive_json()
        assert latest["confidence_threshold"] == .7
        assert latest["revision"] == changed["revision"] + 1
        assert client.put("/api/settings", json={"mode": "manual"}).is_success
        assert not any(zone["auto_control_enabled"] for zone in ws.receive_json()["zones"])
        assert client.put("/api/settings", json={"mode": "automatic"}).is_success
        assert all(zone["auto_control_enabled"] for zone in ws.receive_json()["zones"])


def test_bad_token_never_logged(client, caplog):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/edge", headers={"x-device-token": "wrong-device-only"}) as ws:
            ws.receive_json()
    assert "test-device-only" not in caplog.text
    assert "wrong-device-only" not in caplog.text


def test_failed_reset_stays_latched(client, monkeypatch):
    edge = client.app.state.edge_service
    with client.websocket_connect("/ws/edge", headers=TOKEN) as ws:
        ws.send_json({**HELLO, "emergency": True})
        assert ws.receive_json()["active"] is True
        assert ws.receive_json()["type"] == "hello_ack"
        assert ws.receive_json()["type"] == "config"
        monkeypatch.setattr(edge, "command", AsyncMock(side_effect=TimeoutError))
        assert client.post("/api/system/reset").status_code == 503
        assert client.get("/api/system/status").json()["emergency"]
        assert client.post("/api/detection/start").status_code == 409


def test_edge_events_persist_once(client):
    edge = client.app.state.edge_service
    assert not client.get("/api/analytics/summary").json()["has_history"]
    for _ in range(2):
        edge._handle_relay_event({"relay_id": 1, "effective_state": "on"})
        edge._handle_occupancy_state({"zones": [{"zone_id": 1, "occupied": True}]})
    assert len(client.get("/api/analytics/events").json()) == 1
    assert len(client.get("/api/analytics/occupancy").json()) == 1
    assert client.get("/api/analytics/summary").json()["relay_activations"] == 1


def test_energy_carries_state_and_excludes_unconfirmed_events(client):
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        for hours, on, ack in [(26, True, True), (18, False, False), (12, False, True)]:
            db.add(RelayEvent(timestamp=now - timedelta(hours=hours), relay_id=1, previous_state=not on,
                              new_state=on, source="test", acknowledged=ack))
    result = client.get("/api/analytics/summary").json()
    assert result["actual_energy_kwh"] == pytest.approx(.108, abs=.0001)
    assert result["baseline_energy_kwh"] == pytest.approx(.216)
    assert result["zone_usage"][1]["baseline_kwh"] == 0
    assert len(result["timeline"]) == 24
    assert result["timeline"][0]["adaptive_watts"] == 9
    assert result["timeline"][-1]["adaptive_watts"] == 0
    assert result["timeline"][-1]["cumulative_cost_saved"] == result["cost_saved"]


@pytest.fixture
def fixed_energy_time(monkeypatch):
    import app.services.energy_service as module
    fixed = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed.replace(tzinfo=None)

    monkeypatch.setattr(module, "datetime", FixedDatetime)
    return fixed


@pytest.mark.parametrize("source,previous,on,activations", [
    ("edge", False, True, 1),
    ("edge_snapshot", True, True, 0),
    ("edge_snapshot", False, False, 0),
])
def test_energy_starts_at_first_observation(client, fixed_energy_time, source, previous, on, activations):
    now = fixed_energy_time
    with SessionLocal.begin() as db:
        relay = db.get(Relay, 1)
        relay.rated_wattage = 100
        relay.state = on
        db.add(RelayEvent(timestamp=now - timedelta(minutes=15), relay_id=1,
                          previous_state=previous, new_state=on, source=source, acknowledged=True))
    with SessionLocal() as db:
        result = EnergyService(Settings(), RuntimeState()).summary(db, since=now - timedelta(hours=1), buckets=4)
    assert result["baseline_energy_kwh"] == pytest.approx(0.025)
    assert result["actual_energy_kwh"] == pytest.approx(0.025 if on else 0)
    assert result["relay_activations"] == activations
    assert result["timeline"][0]["baseline_watts"] is None


def test_energy_does_not_infer_history_from_current_state(client, fixed_energy_time):
    with SessionLocal.begin() as db:
        db.get(Relay, 1).state = True
    with SessionLocal() as db:
        result = EnergyService(Settings(), RuntimeState()).summary(db, since=fixed_energy_time - timedelta(hours=1))
    assert result["baseline_energy_kwh"] == 0
    assert result["actual_energy_kwh"] == 0
    assert not result["has_history"]


def test_reconnect_snapshot_updates_state_without_activation(client, fixed_energy_time):
    now = fixed_energy_time
    with SessionLocal.begin() as db:
        db.get(Relay, 1).rated_wattage = 100
        db.add(RelayEvent(timestamp=now - timedelta(hours=2), relay_id=1, previous_state=True,
                          new_state=False, source="edge", acknowledged=True))
        db.add(RelayEvent(timestamp=now - timedelta(minutes=15), relay_id=1, previous_state=True,
                          new_state=True, source="edge_snapshot", acknowledged=True))
    with SessionLocal() as db:
        result = EnergyService(Settings(), RuntimeState()).summary(db, since=now - timedelta(hours=1))
    assert result["baseline_energy_kwh"] == pytest.approx(.1)
    assert result["actual_energy_kwh"] == pytest.approx(.025)
    assert result["relay_activations"] == 0


def test_energy_counts_runtime_that_crosses_the_report_window(client, fixed_energy_time):
    now = fixed_energy_time
    with SessionLocal.begin() as db:
        relay = db.get(Relay, 1)
        relay.rated_wattage = 100
        relay.state = True
        db.add(RelayEvent(timestamp=now - timedelta(minutes=90), relay_id=1, previous_state=False,
                          new_state=True, source="test", acknowledged=True))
        db.add(RelayEvent(timestamp=now - timedelta(minutes=30), relay_id=1, previous_state=True,
                          new_state=False, source="test", acknowledged=True))

    with SessionLocal() as db:
        result = EnergyService(Settings(), RuntimeState()).summary(
            db, since=now - timedelta(minutes=60)
        )

    assert result["actual_energy_kwh"] == pytest.approx(0.05, abs=0.000001)
    assert result["baseline_energy_kwh"] == pytest.approx(0.1, abs=0.000001)
    assert result["energy_saved_kwh"] == pytest.approx(0.05, abs=0.000001)
    assert result["zone_usage"][0]["runtime_seconds"] == pytest.approx(1800, abs=0.1)


def test_energy_counts_relay_stays_on_for_full_report_window(client, fixed_energy_time):
    now = fixed_energy_time
    with SessionLocal.begin() as db:
        relay = db.get(Relay, 1)
        relay.rated_wattage = 100
        relay.state = True
        db.add(RelayEvent(timestamp=now - timedelta(minutes=90), relay_id=1, previous_state=False,
                          new_state=True, source="test", acknowledged=True))

    with SessionLocal() as db:
        result = EnergyService(Settings(), RuntimeState()).summary(
            db, since=now - timedelta(minutes=60)
        )

    assert result["actual_energy_kwh"] == pytest.approx(0.1, abs=0.000001)
    assert result["baseline_energy_kwh"] == pytest.approx(0.1, abs=0.000001)
    assert result["energy_saved_kwh"] == pytest.approx(0.0, abs=0.000001)


def test_empty_result_and_resolution_change_remove_stale_tracks():
    tracker = TrackingService()
    frame = np.zeros((48, 48, 3), dtype=np.uint8)
    tracker.update([{"bbox": [0, 0, 24, 24]}], frame)
    tracker.update([], frame)
    assert tracker.advance(frame) == []
    tracker.update([{"bbox": [0, 0, 24, 24]}], frame)
    assert tracker.advance(frame[:24]) == []


def test_stalled_or_stopped_camera_does_not_return_cached_images():
    camera = CameraService(Settings(), RuntimeState())
    camera._frame = camera._processed_frame = np.zeros((10, 10, 3), dtype=np.uint8)
    camera._captured_at = time.monotonic() - 2
    assert camera.jpeg() is None
    camera.stop()
    assert camera._frame is camera._processed_frame is None


@pytest.mark.asyncio
async def test_replacement_session_discards_old_results_and_fails_pending_command():
    edge = EdgeInferenceService(Settings(), RuntimeState())
    first, second = AsyncMock(), AsyncMock()
    await edge.connect(first)
    edge._latest_result = [{"tracking_id": 3}]
    pending = asyncio.create_task(edge.command({"command_id": "pending"}))
    await asyncio.sleep(0)
    await edge.connect(second)
    with pytest.raises(ConnectionError):
        await pending
    await edge.disconnect(first)
    assert edge.websocket is second
    assert edge.pop_latest_result() is None
    assert not edge.ready


@pytest.mark.asyncio
async def test_malformed_result_is_not_vacancy():
    edge = EdgeInferenceService(Settings(), RuntimeState())
    await edge.connect(AsyncMock())
    edge.state.detection.model_loaded = True
    transform = FrameTransform(288, 160, 288, 160, 1, 0, 0)
    edge._pending_frame = PendingFrame(1, time.monotonic(), transform)
    await edge.handle_text('{"type":"inference_result","frame_id":1,"detections":[{"confidence":0.7,"bbox":[0,1,NaN,2]}]}')
    assert edge.state.edge.protocol_errors == 1
    assert edge.pop_latest_result() is None
    edge._pending_frame.sent_at -= 3
    await edge.handle_text('{"type":"inference_result","frame_id":1,"detections":[]}')
    assert edge.state.edge.late_results == 1
    assert edge.pop_latest_result() is None


def test_frame_rejects_unknown_pixel_format():
    packet = bytearray(pack_frame(1, bytes(8), 2, 2))
    packet[5] = 99
    with pytest.raises(ValueError):
        unpack_frame(bytes(packet))


def test_camera_reads_before_publishing_after_reconnect(monkeypatch):
    import app.services.camera_service as module

    camera = CameraService(Settings(), RuntimeState())
    ticks = iter(range(0, 200, 6))
    monkeypatch.setattr(module, "time", type("Clock", (), {
        "monotonic": lambda: next(ticks),
        "sleep": lambda _: camera._stop.set(),
    }))
    frame = np.zeros((12, 21, 3), dtype=np.uint8)

    class Capture:
        def read(self):
            return True, frame

    opens = iter((False, True))
    camera._capture = Capture()
    monkeypatch.setattr(camera, "_open", lambda: next(opens))
    camera._capture_loop()
    assert camera._frame is frame
    assert camera.state.camera.connected


def test_hello_synchronizes_relay_without_counting_activation(client):
    with client.websocket_connect("/ws/edge", headers=TOKEN) as ws:
        ws.send_json({**HELLO, "relay_states": [{"relay_id": 1, "effective_state": "on"}]})
        assert ws.receive_json()["type"] == "hello_ack"
        assert ws.receive_json()["type"] == "config"
        assert client.get("/api/relays").json()[0]["state"] == "on"
        assert client.get("/api/analytics/summary").json()["relay_activations"] == 0


@pytest.mark.asyncio
async def test_ack_cannot_confirm_wrong_relay():
    edge = EdgeInferenceService(Settings(), RuntimeState())
    await edge.connect(AsyncMock())
    command = asyncio.create_task(edge.command({"command_id": "test", "relay_id": 1}))
    await asyncio.sleep(0)
    edge._handle_ack({"command_id": "test", "success": True, "relay_id": 2, "effective_state": "on"})
    with pytest.raises(ConnectionError):
        await command
    assert not edge.state.relays


def test_camera_selection_round_trips_and_invalid_rate_rejected(client):
    assert client.post("/api/camera/select", json={"index": 2, "width": 640, "height": 480}).is_success
    config = client.get("/api/settings").json()
    assert (config["camera_index"], config["camera_width"], config["camera_height"]) == (2, 640, 480)
    with pytest.raises(ValueError):
        Settings(edge_low_motion_fps=0)


def test_zone_layout_save_is_atomic(client):
    before = client.get("/api/zones").json()
    revision = client.get("/api/edge/status").json()["configuration_revision"]
    layout = [dict(item) for item in before]
    layout[0].update(name="Window", relay_ids=[1, 2])
    layout[-1]["relay_ids"] = [4]
    assert client.put("/api/zones", json=layout).status_code == 422
    assert client.get("/api/zones").json() == before
    assert client.put("/api/zones", json=layout[:-1]).status_code == 409
    assert client.put("/api/zones", json=[layout[0]] * len(layout)).status_code == 409
    assert client.get("/api/edge/status").json()["configuration_revision"] == revision
    layout[-1]["relay_ids"] = [3]
    response = client.put("/api/zones", json=layout)
    assert response.json() == layout
    assert client.get("/api/zones").json() == layout
    assert client.get("/api/edge/status").json()["configuration_revision"] == revision + 1
