import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.services.edge_inference_service import EdgeInferenceService, PendingFrame
from app.services.edge_protocol import FrameTransform
from app.services.state import RuntimeState

path = Path(__file__).resolve().parents[2] / "scripts/benchmark_edge.py"
spec = importlib.util.spec_from_file_location("benchmark_edge", path)
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


def test_fps_is_measured_from_completed_frames(monkeypatch):
    edge = EdgeInferenceService(Settings(), RuntimeState())
    transform = FrameTransform(288, 160, 288, 160, 1, 0, 0)
    for frame in range(4):
        now = 20 + frame * .25
        monkeypatch.setattr("app.services.edge_inference_service.time", SimpleNamespace(monotonic=lambda: now))
        edge._pending_frame = PendingFrame(frame, now - .08, transform)
        edge._handle_inference_result({"frame_id": frame, "inference_ms": 50, "detections": []})
        if not frame:
            assert edge.state.edge.inference_fps == 0
    assert edge.state.edge.inference_fps == 4
    assert edge.state.detection.fps == 4
    assert edge.measurements(2)["frames"][0]["sequence"] == 3
    assert len(edge.measurements(2)["frames"]) == 2
    old_session = edge.measurements(0)["session"]
    edge.discard_frames()
    assert edge.state.edge.inference_fps == 0
    assert edge.state.edge.round_trip_ms == 0
    assert not edge.measurements(0)["frames"]
    assert edge.measurements(0)["session"] != old_session


def test_measurements_offline_and_invalid_cursor(client):
    data = client.get("/api/edge/measurements").json()
    assert not data["ready"] and data["frames"] == []
    assert client.get("/api/edge/measurements?after=-1").status_code == 422


def test_benchmark_accounts_for_all_frames_and_elapsed_time():
    frames = [{"sequence": n, "inference_ms": 50, "round_trip_ms": 250 if n > 18 else 80}
              for n in range(1, 21)]
    result = benchmark.summarize(frames, [25, 25, 25, 25], 4)
    assert result["inference_fps"] == 5
    assert result["round_trip_ms_p95"] == 250
    assert not result["gates"]["edge_at_least_7_fps"]
    assert not result["gates"]["round_trip_p95_at_most_200_ms"]
    assert benchmark.percentile(list(range(1, 21)), .95) == 19


@pytest.mark.parametrize("frames", [
    [],
    [{"sequence": 1, "inference_ms": 0, "round_trip_ms": 10}],
    [{"sequence": 1, "inference_ms": float("nan"), "round_trip_ms": 10}],
    [{"sequence": n, "inference_ms": 20, "round_trip_ms": 30} for n in (1, 3)],
])
def test_benchmark_rejects_incomplete_or_invalid_measurements(frames):
    with pytest.raises(ValueError):
        benchmark.summarize(frames, [24], 1)


def test_benchmark_skips_old_frames_and_rejects_reconnects(monkeypatch):
    from io import BytesIO
    import json

    initial = {
        "ready": True, "session": "first", "camera_index": 0, "camera_fps": 24,
        "completed_frames": 90, "timed_out_frames": 0, "late_results": 0,
        "monotonic_seconds": 100, "dropped_keyframes": 0, "device_id": "test",
        "firmware_version": "test", "model_version": "test", "frames": [{"sequence": 90}],
    }
    current = {**initial, "completed_frames": 91, "monotonic_seconds": 101,
               "frames": [{"sequence": 91, "round_trip_ms": 80, "inference_ms": 50}]}
    monkeypatch.setattr(benchmark, "time", SimpleNamespace(sleep=lambda _: None))

    def fetch(url, timeout):
        sample = initial if url.endswith("after=0") else current
        return BytesIO(json.dumps(sample).encode())

    monkeypatch.setattr(benchmark, "urlopen", fetch)
    result = benchmark.measure("http://localhost", 1)
    assert result["samples"] == 1
    assert result["inference_fps"] == 1
    assert result["frames"] == current["frames"]
    current["session"] = "replacement"
    with pytest.raises(ValueError, match="Session"):
        benchmark.measure("http://localhost", 1)
