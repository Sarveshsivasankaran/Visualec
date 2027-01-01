import sys
import threading
import time
from collections.abc import Iterable

import cv2
import numpy as np

from ..config import Settings
from .state import RuntimeState, now_iso


class CameraService:
    def __init__(self, settings: Settings, state: RuntimeState) -> None:
        self.settings = settings
        self.state = state
        self._capture: cv2.VideoCapture | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._frame_lock = threading.Lock()
        self._captured_at = 0.0
        self._lifecycle = threading.RLock()
        self._frame: np.ndarray | None = None
        self._processed_frame: np.ndarray | None = None
        self._index = settings.camera_index
        self._width = settings.camera_width
        self._height = settings.camera_height
        self._fallback_applied = False

    @staticmethod
    def list_devices(max_devices: int = 6) -> list[dict]:
        devices = []
        for index in range(max_devices):
            capture = cv2.VideoCapture(index, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
            if capture.isOpened():
                devices.append({"index": index, "name": f"Camera {index}", "available": True})
            capture.release()
        return devices

    def configure(self, index: int, width: int, height: int) -> None:
        with self._lifecycle:
            self._configure(index, width, height)

    def _configure(self, index: int, width: int, height: int) -> None:
        if (index, width, height) == (self._index, self._width, self._height):
            return
        was_running = self.state.camera.running
        if was_running:
            self.stop()
        self._index, self._width, self._height = index, width, height
        self.settings.camera_index, self.settings.camera_width, self.settings.camera_height = index, width, height
        self._fallback_applied = False
        if was_running:
            self.start()

    def start(self) -> None:
        with self._lifecycle:
            self._start()

    def _start(self) -> None:
        if self._thread and self._thread.is_alive():
            if self._stop.is_set():
                raise RuntimeError("Previous camera worker is still stopping")
            return
        self._stop.clear()
        self.state.camera.running = True
        self.state.camera.health = "starting"
        self._thread = threading.Thread(target=self._worker, name="visualec-camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lifecycle:
            self._stop.set()
            self.state.camera.running = False
            self._clear_frames()
            if self._thread:
                self._thread.join(timeout=3)
                if not self._thread.is_alive():
                    self._thread = None
            self.state.camera.health = "stopped"

    def _worker(self) -> None:
        try:
            self._capture_loop()
        except cv2.error as exc:
            self.state.camera.error = str(exc)
            self.state.camera.health = "error"
        finally:
            if self._capture is not None:
                self._capture.release()
                self._capture = None
            self.state.camera.running = False
            self._clear_frames()

    def _clear_frames(self) -> None:
        with self._frame_lock:
            self._frame = self._processed_frame = None
            self._captured_at = 0.0
            self.state.camera.connected = False
            self.state.camera.fps = 0.0

    def latest_frame(self, processed: bool = True) -> np.ndarray | None:
        with self._frame_lock:
            if time.monotonic() - self._captured_at > 1.0:
                if self.state.camera.connected:
                    self.state.camera.connected = False
                    self.state.camera.health = "stalled"
                return None
            selected = self._processed_frame if processed and self._processed_frame is not None else self._frame
            return None if selected is None else selected.copy()

    def set_processed_frame(self, frame: np.ndarray) -> None:
        with self._frame_lock:
            if self._frame is not None and self._frame.shape == frame.shape:
                self._processed_frame = frame.copy()

    def jpeg(self) -> bytes | None:
        frame = self.latest_frame()
        if frame is None:
            return None
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        return encoded.tobytes() if ok else None

    def mjpeg(self) -> Iterable[bytes]:
        while self.state.camera.running:
            jpeg = self.jpeg()
            if jpeg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            time.sleep(0.05)

    def _open(self) -> bool:
        if self._capture is not None:
            try:
                self._capture.release()
            except Exception:
                pass
            self._capture = None
            time.sleep(0.5)
        capture = cv2.VideoCapture(self._index, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        if not capture.isOpened():
            capture.release()
            return False
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
        capture.set(cv2.CAP_PROP_FPS, self.settings.camera_fps)
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._capture = capture
        return True

    def _capture_loop(self) -> None:
        connected = self._open()
        if not connected:
            self.state.camera.error = "Camera unavailable; reconnecting"
            self.state.camera.health = "error"
            self.state.alert("error", self.state.camera.error)
        frame_count, window_start = 0, time.monotonic()
        slow_windows = 0
        reconnect_at = time.monotonic() + 5
        while not self._stop.is_set():
            if not connected:
                if time.monotonic() >= reconnect_at:
                    connected = self._open()
                    reconnect_at = time.monotonic() + 5
                    if connected:
                        self.state.camera.error = None
                        self.state.alert("info", "Camera connected")
                if not connected:
                    self.state.camera.connected = False
                    self.state.camera.health = "reconnecting"
                    time.sleep(.1)
                    continue
                frame_count, window_start = 0, time.monotonic()
            if self._stop.is_set():
                break
            assert self._capture is not None
            ok, frame = self._capture.read()
            if self._stop.is_set():
                break
            if not ok or frame is None:
                self._clear_frames()
                self._capture.release()
                self._capture = None
                connected = False
                reconnect_at = time.monotonic() + 5
                self.state.camera.health = "reconnecting"
                self.state.camera.error = "Camera disconnected; reconnecting"
                self.state.alert("error", self.state.camera.error)
                continue
            with self._frame_lock:
                self._frame = frame
                self._captured_at = time.monotonic()
                self.state.camera.error = None
            frame_count += 1
            elapsed = time.monotonic() - window_start
            if elapsed >= 1:
                measured_fps = frame_count / elapsed
                self.state.camera.fps = round(measured_fps, 1)
                if (
                    not self._fallback_applied
                    and self._width >= 1280
                    and self._height >= 720
                    and measured_fps < self.settings.camera_fps * 0.8
                ):
                    slow_windows += 1
                else:
                    slow_windows = 0
                if slow_windows >= 3:
                    self._clear_frames()
                    frame_count, window_start = 0, time.monotonic()
                    if self._capture is not None:
                        self._capture.release()
                        self._capture = None
                    time.sleep(0.5)
                    self._width, self._height = 640, 480
                    self._fallback_applied = True
                    connected = self._open()
                    slow_windows = 0
                    self.state.record_event(
                        "camera",
                        "C270 changed to 640×480 to preserve the 24 FPS capture target",
                        source="camera",
                        status="fallback",
                    )
                    continue
                frame_count, window_start = 0, time.monotonic()
            if frame is not None:
                self.state.camera.connected = True
                self.state.camera.health = "healthy"
                self.state.camera.last_frame_at = now_iso()
                self.state.camera.index = self._index
                self.state.camera.width = frame.shape[1]
                self.state.camera.height = frame.shape[0]
            time.sleep(0.001)
