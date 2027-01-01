"""Quality contract shared by the model packager and deployment scripts."""


def validate_quality(quality: dict, require_hardware: bool = False) -> bool:
    def metric(key: str, low: float, high: float) -> None:
        value = quality.get(key)
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}")

    if quality.get("synthetic_data") is not False or type(quality.get("frames")) is not int or quality["frames"] < 1:
        raise ValueError("Expected a nonempty, real-frame evaluation")
    metric("student_teacher_recall_ratio", 0.90, 1)
    metric("int8_teacher_recall_ratio", 0.90, 1)
    metric("int8_map50_drop_points", 0, 3)
    if quality.get("qat_required"):
        raise ValueError("Quantization-aware training is still required")
    hardware = quality.get("source") == "held_out_physical_c270_and_recorded_esp_packets"
    if require_hardware:
        if not hardware:
            raise ValueError("Missing physical ESP evaluation")
        metric("esp_teacher_recall_ratio", 0.90, 1)
    recall = quality.get("esp_teacher_recall_ratio")
    return hardware and type(recall) in (int, float) and 0.90 <= recall <= 1
