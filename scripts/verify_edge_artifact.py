from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ml"))
from release_checks import validate_quality


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Deployment gate for a Visualec edge model release")
    parser.add_argument("artifact_dir", type=Path)
    parser.add_argument("--require-hardware", action="store_true")
    args = parser.parse_args()
    metadata_path = args.artifact_dir / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if (metadata.get("target") != "esp32s3" or metadata.get("classes") != ["person"]
            or metadata.get("quantization") != "ESP-PPQ INT8 PTQ" or metadata.get("schema") != 1):
        raise SystemExit("Unexpected model target, classes, quantization or schema")
    if metadata.get("synthetic_data") is not False:
        raise SystemExit("Artifact provenance does not explicitly prohibit synthetic data")
    if metadata.get("input") != {"width": 288, "height": 160, "pixel_format": "RGB565LE"}:
        raise SystemExit("Artifact input contract does not match the firmware protocol")
    if not re.fullmatch(r"[A-Za-z0-9_.+-]{1,96}", metadata.get("artifact_version", "")):
        raise SystemExit("Invalid artifact version")
    required = {"visualec_pico.espdl", "visualec_pico.onnx", "quality.json", "training_source_manifest.json"}
    if metadata.get("training_source_manifest") != "training_source_manifest.json" or set(metadata.get("files", {})) != required:
        raise SystemExit("Missing or unexpected release files")
    source_manifest_path = args.artifact_dir / "training_source_manifest.json"
    if not source_manifest_path.is_file():
        raise SystemExit("Release does not include its training-source manifest")
    source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    if source_manifest.get("source") != "physical_logitech_c270" or source_manifest.get("synthetic_data") is not False:
        raise SystemExit("Training-source manifest is not a verified physical C270 dataset")
    for name, expected in metadata["files"].items():
        path = args.artifact_dir / name
        if path.resolve().parent != args.artifact_dir.resolve() or not path.is_file():
            raise SystemExit(f"Invalid release file: {name}")
        if not path.stat().st_size or path.stat().st_size != expected["bytes"] or digest(path) != expected["sha256"]:
            raise SystemExit(f"Artifact verification failed for {name}")
    if (args.artifact_dir / "visualec_pico.espdl").stat().st_size > 1_000_000:
        raise SystemExit("ESP-DL artifact exceeds the 1 MB deployment budget")
    quality = json.loads((args.artifact_dir / "quality.json").read_text(encoding="utf-8"))
    if metadata.get("quality") != quality:
        raise SystemExit("Metadata quality differs from the packaged evaluation")
    try:
        validated = validate_quality(quality, args.require_hardware)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if args.require_hardware and (metadata.get("hardware_validated") is not True or not validated):
        raise SystemExit("Release deployment requires recorded physical ESP recall >=90%")
    print(f"Verified {len(metadata['files'])} files; model SHA-256 {metadata['files']['visualec_pico.espdl']['sha256']}")


if __name__ == "__main__":
    main()
