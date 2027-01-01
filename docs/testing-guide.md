# Testing guide

## Host gates

```powershell
cd backend
pytest -q
cd ..\frontend
npm test
npm run lint
npm run build
```

Tests cover RGB565 preprocessing, VEC1 serialization/CRC, coordinate restoration, late-result rejection, temporal tracking, polygon assignment, configuration revision handling, and the 15-event live-state limit. Disconnect the ESP and confirm the dashboard reports edge inference unavailable without local or fabricated detections.

## Relay controller tests

These checks run the ESP-IDF relay controller with a manually advanced clock and stand-ins for GPIO and FreeRTOS. They cover timing, output polarity, deleted zones, link recovery, emergency priority and the rejection of delayed ON commands. They do not exercise electrical outputs or concurrent tasks.

Run from the project root in a shell with a host C++17 compiler.

```sh
cd firmware/visualec_edge_espidf
c++ -std=c++17 -Imain -Itests/stubs main/relay_controller.cpp tests/relay_controller_test.cpp -o relay-check
./relay-check
```

The test process returns zero on success. A failure returns the line number of the failed check. Keep the stub include directory out of the ESP-IDF build.

## Isolated ESP-Clang build check

Activate ESP-IDF 6.0.2 with Espressif Clang 20.1.1, CMake, Ninja and the IDF Python environment on PATH. From the repository root run:

```powershell
python scripts/check_edge_build.py D:/workspace/visualec-compile-check
```

Choose a new output directory for each check. The script stages the bootstrap firmware and the bundled ESP-DL 3.3.11 sources there, adjusts the C++ declarations for the S3 prebuilt model library, disables incompatible vectorization and optimizes model registration for size. It builds offline and runs the IDF partition checks. It leaves the original components, build directory and saved configuration untouched. The resulting image is for compilation checks only. Use the normal deployment workflow for hardware.

## Model gates

Use held-out sessions recorded separately from training and calibration. Compare YOLOv8n teacher, floating student, quantized host graph, and physical ESP output. The release gate requires at least 90% teacher person recall and no more than a three-point mAP50 loss from floating student to INT8. Every evaluated frame must trace to a physical C270 session manifest.

## Physical hardware acceptance

Run `scripts/benchmark_edge.py` while the physical C270, ESP32-S3 N16R8, and low-voltage relay loads are connected. Run during sustained motion after the camera and detector have warmed up. Save raw WebSocket/device packets with the benchmark report.

```powershell
python scripts/benchmark_edge.py --backend http://127.0.0.1:8187 --duration-seconds 60 --output benchmark.json
```

Use the actual backend port. The report records the connected model and firmware, frame timings, throughput and camera rates. It cannot establish the camera model or hardware provenance on its own. Keep the physical setup details with the results. A reconnect, late result, timeout or lost frame history invalidates the run.

| Gate | Requirement |
|---|---:|
| Camera tracking and zone output | at least 24 Hz |
| Edge inference during high motion | at least 7 FPS |
| ESP preprocessing + inference median | at most 140 ms |
| Detection round trip p95 | at most 200 ms, no backlog |
| Relay transition after delay expires | at most 300 ms |
| Occupied-room soak | no false OFF in 60 minutes |
| Vacancy | OFF by deactivation delay + 300 ms |

Also verify manual OFF and ON yield back to automatic with the specified activation/deactivation timing. Exercise emergency, Wi-Fi loss, backend loss, camera heartbeat loss, corrupt frames, stale results, reboot, model-hash mismatch, configuration revision mismatch, and relay active-level polarity. Hardware results remain “not measured” until this physical procedure produces evidence; do not substitute estimates or simulation.
