from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * fraction) - 1)]


def summarize(frames: list[dict], camera_rates: list[float], elapsed: float) -> dict:
    if not frames or not camera_rates or not math.isfinite(elapsed) or elapsed <= 0:
        raise ValueError("No completed frames or invalid measurement interval")
    for sequence, frame in enumerate(frames, frames[0]["sequence"]):
        if frame["sequence"] != sequence:
            raise ValueError("Missing or duplicated frames in benchmark")
        for key in ("inference_ms", "round_trip_ms"):
            value = frame[key]
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid measurement for {key}")
    if any(not math.isfinite(rate) or rate < 0 for rate in camera_rates):
        raise ValueError("Invalid camera rate")
    report = {
        "duration_seconds": elapsed,
        "samples": len(frames),
        "camera_fps_median": statistics.median(camera_rates),
        "inference_fps": len(frames) / elapsed,
        "inference_ms_median": statistics.median(frame["inference_ms"] for frame in frames),
        "round_trip_ms_p95": percentile([frame["round_trip_ms"] for frame in frames], .95),
    }
    report["gates"] = {
        "camera_at_least_24_fps": report["camera_fps_median"] >= 24,
        "edge_at_least_7_fps": report["inference_fps"] >= 7,
        "inference_at_most_140_ms": report["inference_ms_median"] <= 140,
        "round_trip_p95_at_most_200_ms": report["round_trip_ms_p95"] <= 200,
    }
    return report


def measure(backend: str, duration: float) -> dict:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Duration must be positive and finite")

    def read(after: int) -> dict:
        url = f"{backend.rstrip('/')}/api/edge/measurements?after={after}"
        with urlopen(url, timeout=3) as response:
            data = json.load(response)
        if not data["ready"]:
            raise ValueError("Camera and ESP32 must stay connected with detection running")
        return data

    initial = read(0)
    cursor = initial["completed_frames"]
    elapsed = 0.0
    frames = []
    camera_rates = []
    while elapsed < duration:
        time.sleep(min(1, duration - elapsed))
        sample = read(cursor)
        if sample["session"] != initial["session"] or sample["camera_index"] != initial["camera_index"]:
            raise ValueError("Session or camera changed during measurement")
        if sample["timed_out_frames"] != initial["timed_out_frames"] or sample["late_results"] != initial["late_results"]:
            raise ValueError("A frame timed out or arrived late during the benchmark")
        seconds = sample["monotonic_seconds"] - initial["monotonic_seconds"]
        if seconds <= elapsed or not math.isfinite(seconds):
            raise ValueError("Backend clock did not advance")
        elapsed = seconds
        if len(sample["frames"]) != sample["completed_frames"] - cursor:
            raise ValueError("Measurement history lost between polls")
        frames.extend(sample["frames"])
        camera_rates.append(sample["camera_fps"])
        cursor = sample["completed_frames"]

    report = summarize(frames, camera_rates, elapsed)
    report.update({
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "source": "visualec_edge_telemetry",
        "device_id": initial["device_id"],
        "camera_index": initial["camera_index"],
        "firmware_version": initial["firmware_version"],
        "model_version": initial["model_version"],
        "dropped_keyframes_final": sample["dropped_keyframes"],
        "frames": frames,
        "camera_fps_samples": camera_rates,
    })
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure Visualec edge throughput during sustained motion")
    parser.add_argument("--backend", default="http://localhost:8000")
    parser.add_argument("--duration-seconds", type=float, default=60)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = measure(args.backend, args.duration_seconds)
    except (ValueError, URLError, TimeoutError, KeyError) as error:
        raise SystemExit(f"Invalid benchmark: {error}") from error
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key not in ("frames", "camera_fps_samples")}, indent=2))
    if not all(report["gates"].values()):
        raise SystemExit("One or more physical performance gates failed")


if __name__ == "__main__":
    main()
