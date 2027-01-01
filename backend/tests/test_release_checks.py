import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml"))

from evaluate_real_pipeline import agreement_recall, average_precision_50
from release_checks import validate_quality


QUALITY = {
    "frames": 5, "synthetic_data": False,
    "source": "held_out_physical_c270_and_recorded_esp_packets",
    "student_teacher_recall_ratio": .9, "int8_teacher_recall_ratio": .9,
    "int8_map50_drop_points": 3, "esp_teacher_recall_ratio": .9,
}


def test_empty_teacher_cannot_pass_evaluation():
    with pytest.raises(ValueError):
        agreement_recall([{"teacher": []}], "float_student", .5)
    with pytest.raises(ValueError):
        average_precision_50([{"teacher": []}], "float_student")


@pytest.mark.parametrize("field,value", [
    ("frames", 0), ("int8_map50_drop_points", float("nan")), ("student_teacher_recall_ratio", True),
    ("esp_teacher_recall_ratio", .89), ("source", "held_out_physical_c270"), ("synthetic_data", True),
])
def test_invalid_evidence_is_rejected(field, value):
    with pytest.raises(ValueError):
        validate_quality({**QUALITY, field: value}, require_hardware=True)


def test_package_and_release_gate(tmp_path):
    # File fixtures only exercise packaging. They are not deployment artifacts.
    for name in ["model.espdl", "model.onnx"]:
        (tmp_path / name).write_bytes(b"test fixture")
    (tmp_path / "quality.json").write_text(json.dumps(QUALITY))
    (tmp_path / "manifest.json").write_text(json.dumps({"source": "physical_logitech_c270", "synthetic_data": False}))
    output = tmp_path / "release"
    subprocess.run([sys.executable, ROOT / "ml/package_model.py", "--espdl", tmp_path / "model.espdl",
                    "--onnx", tmp_path / "model.onnx", "--quality", tmp_path / "quality.json",
                    "--training-manifest", tmp_path / "manifest.json", "--output", output], check=True)
    verify = [sys.executable, ROOT / "scripts/verify_edge_artifact.py", output, "--require-hardware"]
    subprocess.run(verify, check=True)
    path = output / "metadata.json"
    metadata = json.loads(path.read_text())
    metadata["quality"]["int8_teacher_recall_ratio"] = 1
    path.write_text(json.dumps(metadata))
    failed = subprocess.run(verify, capture_output=True, text=True)
    assert failed.returncode and "differs" in failed.stderr
