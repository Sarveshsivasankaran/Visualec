from __future__ import annotations

import asyncio
import json
import math
import time
from collections import deque
from dataclasses import dataclass
from uuid import uuid4
from typing import Any

import cv2
import numpy as np
from fastapi import WebSocket

from ..config import Settings
from .edge_protocol import FrameTransform, letterbox_rgb565, pack_frame, restore_bbox
from .state import RuntimeState


@dataclass
class PendingFrame:
    frame_id: int
    sent_at: float
    transform: FrameTransform
    send_done_at: float = 0.0


class EdgeInferenceService:
    """Owns the single, authenticated ESP32 edge session and latest-frame inference queue."""

    def __init__(self, settings: Settings, state: RuntimeState) -> None:
        self.settings = settings
        self.state = state
        self.websocket: WebSocket | None = None
        self._send_lock = asyncio.Lock()
        self._frame_sequence = 0
        self._session = uuid4().hex
        self._measurements: deque[dict] = deque(maxlen=128)
        self._completion_times: deque[float] = deque(maxlen=128)
        self._pending_frame: PendingFrame | None = None
        self._latest_result: list[dict[str, Any]] | None = None
        self._last_send_at = 0.0
        self.last_result_at: float | None = None
        self._previous_motion_gray: np.ndarray | None = None
        self._pending_commands: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._last_occupancy: dict[int, bool] = {}
        self._last_occupancy_send = 0.0

    @property
    def connected(self) -> bool:
        return self.websocket is not None

    @property
    def ready(self) -> bool:
        return self.connected and self.state.detection.model_loaded

    def measurements(self, after: int) -> dict:
        # Called on the same event loop as incoming frames. Never retain images here.
        return {
            "session": self._session,
            "ready": (self.ready and self.state.camera.connected and self.state.detection.running
                      and not self.state.emergency and self.state.detection.error is None),
            "device_id": self.state.edge.device_id,
            "model_version": self.state.edge.model_version,
            "firmware_version": self.state.edge.firmware_version,
            "camera_index": self.state.camera.index,
            "camera_fps": self.state.camera.fps,
            "completed_frames": self.state.edge.completed_frames,
            "dropped_keyframes": self.state.edge.dropped_keyframes,
            "timed_out_frames": self.state.edge.timed_out_frames,
            "late_results": self.state.edge.late_results,
            "monotonic_seconds": time.monotonic(),
            "frames": [sample for sample in self._measurements if sample["sequence"] > after],
        }

    def discard_frames(self) -> None:
        if self._measurements or self._pending_frame is not None:
            self._session = uuid4().hex
        self._measurements.clear()
        self._completion_times.clear()
        self.state.detection.fps = self.state.edge.inference_fps = 0.0
        self.state.edge.inference_ms = self.state.detection.inference_ms = self.state.edge.round_trip_ms = 0.0
        self._pending_frame = self._latest_result = self.last_result_at = None
        self._previous_motion_gray = None
        self._last_send_at = self._last_occupancy_send = 0.0
        self._last_occupancy.clear()

    async def connect(self, websocket: WebSocket) -> None:
        previous = self.websocket
        if previous is not None:
            await self.disconnect(previous)
        self.websocket = websocket
        self._session = uuid4().hex
        if previous is not None:
            try:
                await previous.close(code=1012, reason="superseded by a new edge connection")
            except (OSError, RuntimeError):
                pass
        self.state.edge.last_seen_at = time.time()
        self.state.record_event("edge", "ESP32-S3 edge channel connected", source="ESP-DL", status="online")

    async def disconnect(self, websocket: WebSocket | None = None) -> None:
        if websocket is not None and websocket is not self.websocket:
            return
        self.websocket = None
        self.discard_frames()
        self.state.esp32_connected = False
        self.state.edge.connected = False
        self.state.detection.model_loaded = False
        self.state.detection.error = "ESP32-S3 edge inference offline"
        for future in self._pending_commands.values():
            if not future.done():
                future.set_exception(ConnectionError("edge device disconnected"))
        self._pending_commands.clear()
        self.state.record_event("edge", "ESP32-S3 edge channel disconnected", source="ESP-DL", status="offline")

    async def send_json(self, payload: dict[str, Any]) -> None:
        websocket = self.websocket
        if websocket is None:
            raise ConnectionError("edge device is not connected")
        async with self._send_lock:
            if websocket is not self.websocket:
                raise ConnectionError("edge session replaced")
            await websocket.send_json(payload)

    async def send_binary(self, payload: bytes) -> None:
        websocket = self.websocket
        if websocket is None:
            raise ConnectionError("edge device is not connected")
        async with self._send_lock:
            if websocket is not self.websocket:
                raise ConnectionError("edge session replaced")
            await websocket.send_bytes(payload)

    def motion_score(self, frame: np.ndarray) -> float:
        gray = cv2.cvtColor(cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        score = 1.0
        if self._previous_motion_gray is not None:
            delta = cv2.absdiff(gray, self._previous_motion_gray)
            score = float(np.count_nonzero(delta >= self.settings.edge_motion_pixel_threshold) / delta.size)
        self._previous_motion_gray = gray
        self.state.edge.motion_score = round(score, 4)
        return score

    def _cadence_seconds(self, motion_score: float, force: bool) -> float:
        if force or motion_score >= self.settings.edge_motion_high_threshold:
            return 1.0 / self.settings.edge_high_motion_fps
        if motion_score >= self.settings.edge_motion_medium_threshold:
            return 1.0 / self.settings.edge_medium_motion_fps
        return 1.0 / self.settings.edge_low_motion_fps

    async def maybe_send_frame(self, frame: np.ndarray, motion_score: float, *, force: bool = False) -> bool:
        if not self.ready or not self.state.detection.running or self.state.emergency:
            return False
        now = time.monotonic()
        if self.last_result_at is not None and now - self.last_result_at > (
            self.settings.edge_mandatory_refresh_seconds + self.settings.edge_inference_timeout_seconds
        ):
            self._completion_times.clear()
            self.state.edge.inference_fps = self.state.detection.fps = self.state.edge.round_trip_ms = 0.0
        if self._pending_frame is not None:
            if now - self._pending_frame.sent_at <= self.settings.edge_inference_timeout_seconds:
                return False
            self.state.edge.timed_out_frames += 1
            self.state.edge.dropped_keyframes += 1
            self.state.detection.error = "Edge inference timed out"
            self._pending_frame = None
        cadence = self._cadence_seconds(motion_score, force)
        if now - self._last_send_at < cadence and now - self._last_send_at < self.settings.edge_mandatory_refresh_seconds:
            return False
        payload, transform = letterbox_rgb565(
            frame,
            target_width=self.settings.edge_input_width,
            target_height=self.settings.edge_input_height,
            model_width=self.state.edge.model_input_width,
            model_height=self.state.edge.model_input_height,
        )
        self._frame_sequence = self._frame_sequence % 0xFFFFFFFF + 1
        packet = pack_frame(
            self._frame_sequence,
            payload,
            transform.target_width,
            transform.target_height,
            flags=1 if force else 0,
        )
        sent_at = time.monotonic()
        pending = PendingFrame(self._frame_sequence, sent_at, transform)
        self._pending_frame = pending
        session = self.websocket
        try:
            await self.send_binary(packet)
        except Exception:
            self.state.edge.dropped_keyframes += 1
            await self.disconnect(session)
            return False
        if self.websocket is not session:
            return False
        self._last_send_at = sent_at
        self.state.edge.last_frame_id = pending.frame_id
        return True

    def pop_latest_result(self) -> list[dict[str, Any]] | None:
        result = self._latest_result
        self._latest_result = None
        return result

    async def send_occupancy(self, counts: dict[int, int]) -> None:
        if not self.connected:
            return
        session = self.websocket
        occupancy = {zone_id: count > 0 for zone_id, count in counts.items()}
        now = time.monotonic()
        changed = occupancy != self._last_occupancy
        if not changed and now - self._last_occupancy_send < self.settings.edge_occupancy_heartbeat_seconds:
            return
        try:
            await self.send_json({
                "type": "occupancy",
                "timestamp_us": time.time_ns() // 1_000,
                "configuration_revision": self.state.edge.configuration_revision,
                "zones": [
                    {"zone_id": zone_id, "occupied": occupied, "people_count": counts.get(zone_id, 0)}
                    for zone_id, occupied in sorted(occupancy.items())
                ],
            })
        except Exception:
            await self.disconnect(session)
            return
        if self.websocket is not session:
            return
        self._last_occupancy = occupancy
        self._last_occupancy_send = now

    async def send_config(self, zones: list[dict[str, Any]], relays: list[dict[str, Any]], revision: int) -> None:
        if not self.connected:
            return
        await self.send_json({
            "type": "config",
            "revision": revision,
            "activation_delay_seconds": self.settings.activation_delay_seconds,
            "deactivation_delay_seconds": self.settings.deactivation_delay_seconds,
            "camera_loss_timeout_seconds": self.settings.camera_loss_safety_timeout,
            "confidence_threshold": self.settings.detection_confidence,
            "zones": zones,
            "relays": relays,
        })

    def bump_configuration_revision(self) -> int:
        self._last_occupancy_send = 0.0
        self.state.edge.configuration_revision += 1
        return self.state.edge.configuration_revision

    async def send_current_config(self) -> None:
        if not self.connected:
            return
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        from ..database import SessionLocal
        from ..models import Relay, Zone

        with SessionLocal() as db:
            zones = list(db.scalars(select(Zone).options(selectinload(Zone.mappings)).order_by(Zone.id)).all())
            relays = list(db.scalars(select(Relay).order_by(Relay.id)).all())
            # Polygon coordinates and display metadata stay on the host. The ESP
            # persists this message as one NVS string, even for eight complex zones.
            allow_auto = self.state.mode != "manual" or self.state.emergency
            zone_payload = [
                {
                    "id": zone.id,
                    "enabled": zone.enabled,
                    "relay_ids": [item.relay_id for item in zone.mappings],
                    "auto_control_enabled": allow_auto and all(item.auto_control_enabled for item in zone.mappings),
                }
                for zone in zones
            ]
            relay_payload = [
                {
                    "id": relay.id,
                    "gpio_pin": relay.gpio_pin,
                    "active_low": relay.active_low,
                }
                for relay in relays
            ]
        await self.send_config(zone_payload, relay_payload, self.state.edge.configuration_revision)

    async def sync_current_config(self) -> bool:
        if not self.ready:
            return False
        session = self.websocket
        try:
            await self.send_current_config()
        except (ConnectionError, RuntimeError, OSError):
            await self.disconnect(session)
            return False
        return self.websocket is session

    async def command(self, payload: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
        command_id = str(payload["command_id"])
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending_commands[command_id] = future
        try:
            async with asyncio.timeout(timeout or self.settings.esp32_timeout_seconds):
                try:
                    await self.send_json(payload)
                except (RuntimeError, OSError) as exc:
                    raise ConnectionError("edge send failed") from exc
                response = await future
                if response.get("success") is not True or response.get("relay_id") != payload.get("relay_id"):
                    raise ConnectionError("edge did not confirm command")
                return response
        finally:
            self._pending_commands.pop(command_id, None)

    async def handle_text(self, text: str) -> None:
        try:
            message = json.loads(text)
        except json.JSONDecodeError:
            self.state.edge.protocol_errors += 1
            await self.send_json({"type": "error", "code": "invalid_json"})
            return
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            self.state.edge.protocol_errors += 1
            return
        if not self.ready and message["type"] != "hello":
            self.state.edge.protocol_errors += 1
            return
        try:
            await self._dispatch(message)
        except (TypeError, ValueError, OverflowError):
            self.state.edge.protocol_errors += 1

    async def _dispatch(self, message: dict[str, Any]) -> None:
        self.state.edge.last_seen_at = time.time()
        message_type = message["type"]
        if message_type == "hello":
            await self._handle_hello(message)
        elif message_type == "inference_result":
            self._handle_inference_result(message)
        elif message_type == "metrics":
            self._handle_metrics(message)
        elif message_type == "ack":
            self._handle_ack(message)
        elif message_type == "occupancy_state":
            self._handle_occupancy_state(message)
        elif message_type == "relay_event":
            self._handle_relay_event(message)
        elif message_type == "error":
            self.state.alert("error", str(message.get("message", "ESP32 edge error")))
        else:
            self.state.edge.protocol_errors += 1

    async def _handle_hello(self, message: dict[str, Any]) -> None:
        protocol = int(message.get("protocol", 0))
        input_width = int(message.get("input_width", 0))
        input_height = int(message.get("input_height", 0))
        model_sha256 = str(message.get("model_sha256", ""))
        expected_hash = self.settings.edge_expected_model_sha256.strip().lower()
        rejection = None
        if self.settings.app_env.lower() == "production" and not expected_hash:
            rejection = "Production requires EDGE_EXPECTED_MODEL_SHA256"
        elif protocol != 1:
            rejection = f"Unsupported edge protocol {protocol}"
        elif (input_width, input_height) != (self.settings.edge_input_width, self.settings.edge_input_height):
            rejection = f"Edge input {input_width}x{input_height} does not match configured 288x160"
        elif expected_hash and model_sha256.lower() != expected_hash:
            rejection = "ESP32 model SHA-256 does not match EDGE_EXPECTED_MODEL_SHA256"
        if rejection:
            self.state.detection.model_loaded = False
            self.state.emergency = True
            self.state.mode = "manual"
            self.state.detection.running = False
            self.state.detection.error = rejection
            self.state.alert("critical", rejection)
            await self.send_json({
                "type": "emergency",
                "active": True,
                "command_id": f"edge-reject-{time.time_ns()}",
                "reason": "model_or_protocol_mismatch",
            })
            websocket = self.websocket
            if websocket is not None:
                await websocket.close(code=1008, reason="edge identity rejected")
            await self.disconnect(websocket)
            return
        self.state.edge.device_id = str(message.get("device_id", "visualec-esp32-s3"))
        self.state.edge.firmware_version = str(message.get("firmware_version", "unknown"))
        self.state.edge.model_version = str(message.get("model_version", "unknown"))
        self.state.edge.model_sha256 = model_sha256
        self.state.edge.model_input_width = max(1, int(message.get("model_input_width", input_width)))
        self.state.edge.model_input_height = max(1, int(message.get("model_input_height", input_height)))
        self.state.edge.configuration_revision = max(
            self.state.edge.configuration_revision, int(message.get("configuration_revision", 0))
        )
        outputs = message.get("relay_states", [])
        if isinstance(outputs, list):
            for output in outputs:
                if isinstance(output, dict) and output.get("relay_id") in self.state.relays:
                    self._handle_relay_event({**output, "reason": "reconnect"}, snapshot=True)
        if message.get("emergency") is True:
            self.state.emergency = True
            self.state.mode = "manual"
            self.state.detection.running = False
        if self.state.emergency:
            self.state.manual_overrides.clear()
            await self.send_json({"type": "emergency", "active": True, "command_id": f"restore-{time.time_ns()}"})
        self.state.detection.model_name = self.state.edge.model_version
        self.state.detection.provider = "ESP-DL INT8"
        self.state.detection.error = None
        await self.send_json({"type": "hello_ack", "protocol": 1, "server_time_us": time.time_ns() // 1_000})
        await self.send_current_config()
        self.state.esp32_connected = self.state.edge.connected = True
        self.state.detection.model_loaded = True

    def _handle_inference_result(self, message: dict[str, Any]) -> None:
        frame_id = int(message.get("frame_id", -1))
        pending = self._pending_frame
        if pending is None or pending.frame_id != frame_id:
            self.state.edge.late_results += 1
            return
        if time.monotonic() - pending.sent_at > self.settings.edge_inference_timeout_seconds:
            self._pending_frame = None
            self.state.edge.dropped_keyframes += 1
            self.state.edge.late_results += 1
            self.state.detection.error = "Edge inference timed out"
            return
        inference_ms = float(message.get("inference_ms", 0.0))
        items = message.get("detections")
        if not isinstance(items, list) or not math.isfinite(inference_ms) or inference_ms < 0:
            raise ValueError("invalid inference result")
        detections: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("bbox"), list) or len(item["bbox"]) != 4:
                raise ValueError("invalid detection")
            coords = [float(value) for value in item["bbox"]]
            confidence = float(item.get("confidence", -1))
            if not all(map(math.isfinite, coords)) or not 0 <= confidence <= 1:
                raise ValueError("invalid detection values")
            bbox = restore_bbox(coords, pending.transform)
            if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
                continue
            detections.append({
                "bbox": bbox,
                "confidence": round(confidence, 3),
                "tracking_id": None,
            })
        now = time.monotonic()
        round_trip_ms = (now - pending.sent_at) * 1000
        self._pending_frame = None
        self._latest_result = detections
        self.last_result_at = now
        self.state.edge.inference_ms = round(inference_ms, 1)
        self.state.edge.round_trip_ms = round(round_trip_ms, 1)
        times = self._completion_times
        times.append(now)
        while len(times) > 2 and times[1] <= now - 2:
            times.popleft()
        elapsed = now - times[0]
        self.state.edge.inference_fps = round((len(times) - 1) / elapsed, 1) if elapsed > 0 else 0.0
        self.state.edge.completed_frames += 1
        self._measurements.append({
            "sequence": self.state.edge.completed_frames, "frame_id": frame_id,
            "inference_ms": inference_ms, "round_trip_ms": round_trip_ms,
        })
        self.state.detection.inference_ms = self.state.edge.inference_ms
        self.state.detection.fps = self.state.edge.inference_fps
        self.state.detection.error = None

    def _handle_metrics(self, message: dict[str, Any]) -> None:
        self.state.edge.free_heap_bytes = int(message.get("free_heap_bytes", 0))
        self.state.edge.free_psram_bytes = int(message.get("free_psram_bytes", 0))
        self.state.edge.wifi_rssi = int(message.get("wifi_rssi", 0))

    def _handle_ack(self, message: dict[str, Any]) -> None:
        command_id = str(message.get("command_id", ""))
        future = self._pending_commands.get(command_id)
        if future is not None and not future.done():
            self.state.edge.last_acknowledgement = command_id
            future.set_result(message)

    def _handle_occupancy_state(self, message: dict[str, Any]) -> None:
        if message.get("configuration_revision", self.state.edge.configuration_revision) != self.state.edge.configuration_revision:
            return
        from ..database import SessionLocal
        from ..models import OccupancyEvent
        changes = []
        for item in message.get("zones", []):
            if not isinstance(item, dict):
                continue
            zone_id = item.get("zone_id")
            occupied = item.get("occupied")
            if not isinstance(zone_id, int) or not isinstance(occupied, bool) or zone_id not in self.state.zones:
                continue
            zone = self.state.zones[zone_id]
            previous = zone.occupied
            zone.occupied = occupied
            if occupied and not previous:
                zone.occupied_since = time.monotonic()
            elif previous and not occupied:
                zone.occupied_since = None
            if previous != occupied:
                changes.append(OccupancyEvent(zone_id=zone_id, previous_state=previous, new_state=occupied))
                self.state.record_event(
                    "occupancy",
                    f"{zone.name} became {'occupied' if occupied else 'vacant'}",
                    source="ESP32-S3",
                    status="occupied" if occupied else "vacant",
                    zone_id=zone_id,
                )

        if changes:
            with SessionLocal.begin() as db:
                db.add_all(changes)

    def _handle_relay_event(self, message: dict[str, Any], *, snapshot: bool = False) -> None:
        from ..database import SessionLocal
        from ..models import Relay, RelayEvent
        relay_id = message.get("relay_id")
        effective_state = message.get("effective_state")
        if type(relay_id) is not int or effective_state not in ("on", "off"):
            self.state.edge.protocol_errors += 1
            return
        desired = effective_state == "on"
        with SessionLocal.begin() as db:
            relay = db.get(Relay, relay_id)
            if relay is None:
                self.state.edge.protocol_errors += 1
                return
            if snapshot or relay.state != desired:
                db.add(RelayEvent(relay_id=relay_id, previous_state=desired if snapshot else relay.state,
                                  new_state=desired, source="edge_snapshot" if snapshot else "edge",
                                  acknowledged=True))
                relay.state = desired
        with self.state.lock:
            self.state.relays[relay_id] = desired
        if snapshot:
            return
        self.state.record_event(
            "relay",
            f"Relay {relay_id} turned {effective_state}",
            source="ESP32-S3",
            status="acknowledged",
            relay_id=relay_id,
            state=effective_state,
            reason=message.get("reason", "edge_state_machine"),
        )
