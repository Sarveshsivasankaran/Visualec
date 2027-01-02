<p align="left">
  <img src="frontend/public/visualec-logo.png" alt="Visualec logo" width="64" height="64" />
</p>

# Visualec

Visualec is a physical-hardware edge-vision controller for room energy management. A Logitech C270 supplies real frames to the laptop at 24 FPS. The laptop selects motion keyframes and sends them to an ESP32-S3 N16R8, where an INT8 one-class Visualec-Pico detector runs. The laptop tracks detections between edge results and computes raw polygon-zone occupancy; the ESP32 owns delays, manual overrides, emergency priority, relay GPIO, and fail-safe behavior.

There are no generated frames, simulated detections, simulated telemetry, or silent laptop-inference fallback. When the edge device is absent, inference is reported unavailable.

## Demo & launch video

![Visualec edge-vision room control launch demo](brag/brag.webp)

> Visualec just got a ground-up Dark Graphite command center and multi-load Zone Studio — still pure physical hardware with zero fake frames and no silent laptop fallback. Powered by a Logitech C270, an ESP32-S3 N16R8 running ESP-DL INT8 inference (126 ms, 8 FPS), and ROM CRC32 + PSRAM ping-pong buffering, it hits ~148 ms end-to-end round-trip latency (down from 299 ms, 0 protocol errors) with configurable up-to-4-channel GPIO loads, explicit `Visualec-Setup` provisioning, and a 4-tier NVS-latched relay safety stack.

- **Launch video (with audio):** [brag/brag.mp4](brag/brag.mp4) ([raw MP4](https://github.com/Sarveshsivasankaran/Visualec/raw/main/brag/brag.mp4)) · 20 s, 1920×1080 · inline animation: [brag/brag.webp](brag/brag.webp) · poster: [brag/brag.jpg](brag/brag.jpg) · storyboard & metric provenance: [brag/brag-plan.md](brag/brag-plan.md)
- **Animated walkthrough (with audio):** [PPT'S/Visualec_Animated_Explainer.mp4](PPT'S/Visualec_Animated_Explainer.mp4) ([raw MP4](https://github.com/Sarveshsivasankaran/Visualec/raw/main/PPT'S/Visualec_Animated_Explainer.mp4)) · 72 s

## Data and authority flow

```mermaid
flowchart LR
    C270["Logitech C270\n1280x720 at 24 FPS"] --> CAP["Laptop capture\nand motion selection"]
    CAP -->|"RGB565 keyframe\nlatest frame wins"| EDGE["ESP32-S3 N16R8\nVisualec-Pico INT8"]
    EDGE -->|"boxes + frame_id"| TRACK["Optical-flow / IoU\ntemporal tracker"]
    TRACK --> ZONES["Normalized polygon\nzone occupancy"]
    ZONES -->|"raw heartbeat"| CONTROL["ESP32 monotonic timers\nand priority controller"]
    CONTROL --> RELAY["Physical relay GPIO"]
    TRACK --> UI["FastAPI + React dashboard"]
```

Keyframes are sent at about 8 FPS during high motion, 4 FPS during medium motion, and 1 FPS during low motion, with a refresh at least once per second. The camera/tracker/zone loop still targets 24 Hz. This is a 24 FPS system-output target, not 24 neural inferences per second.

## Repository layout

```text
backend/                         FastAPI capture, edge protocol, tracking, zones, persistence
frontend/                        React dashboard and mouse-driven Zone Studio
firmware/visualec_edge_espidf/   ESP-IDF 5.3+ edge inference and relay controller
firmware/visualec_esp32_s3/      Arduino relay-only rollback image
ml/                              real-C270 capture, teacher labeling, student export/package
scripts/                         artifact verification, deployment, physical benchmark
docs/                            architecture, API, deployment, testing, wiring
reports/                         INT8 quantization and edge latency benchmark report
brag/                            launch video (brag.mp4), inline preview (brag.webp), poster, and plan
.coderabbit/instructions/        CodeRabbit V3 stack-specific review guidance
```

## Run the host application

Use Python 3.11 through 3.14 and Node.js 20 or later. Run the setup commands from the repository root. Keep any existing environment file.

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (!(Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
Push-Location frontend
npm ci
Pop-Location
```

### Local dashboard

On Windows, double-click `Start-Visualec.cmd`. On other platforms, activate the backend environment and run `python scripts/run_local.py`. Keep the terminal open. Ctrl+C stops both processes.

- [Dashboard](http://127.0.0.1:5187/)
- [API docs](http://127.0.0.1:8187/docs)
- [Health](http://127.0.0.1:8187/api/system/health)

The launcher binds to loopback by default. Click **Start camera** on the dashboard to begin capture, or pass `--camera` when starting the launcher. Health reports degraded while a camera or controller is offline. Use `--ui-port` and `--api-port` to change the ports together with the frontend connection settings.

### Connect a Wi-Fi controller

Set a long random `EDGE_DEVICE_TOKEN` in `backend/.env` and use the same token on the board. The ESP32-S3 sends it in the `X-Device-Token` header. The USB cable provides serial diagnostics and flashing. Live telemetry uses Wi-Fi.

On a trusted network, start the launcher with `--lan --api-port 8000` for a board configured to reach `ws://<laptop-ip>:8000/ws/edge`. Only the token-authenticated edge WebSocket is accessible from the network; dashboard API and telemetry remain accessible only from the local host. Do not expose the local dashboard through a public reverse proxy. If port 8000 is in use, select another API port and update the board's URL to match. The Bash development launcher also supports `--lan` and defaults to loopback. For Docker Compose, set `EDGE_DEVICE_TOKEN` in the shell before startup. Open the local dashboard at `http://127.0.0.1:5173`; it proxies dashboard requests internally. Port 8000 is for authenticated board connections; direct LAN dashboard/API requests are blocked. Do not publish the frontend proxy on a non-loopback interface.

## Build and flash the ESP32-S3 firmware

Requirements: ESP-IDF v5.3+ installed, ESP32-S3 board with Octal PSRAM (N16R8 recommended) connected via USB (e.g. `COM11`).

### 1. Build the firmware
Open the **ESP-IDF 5.3+ PowerShell** terminal:
```powershell
cd firmware\visualec_edge_espidf
idf.py set-target esp32s3
idf.py build
```

### 2. Flash to ESP32-S3

Use the detected serial port in place of COM11. Use the generated flash plan so that the selected model partition is written along with the application, bootloader and partition table. Check the relay wiring before flashing.

```powershell
idf.py -p COM11 flash monitor
```

Press Ctrl+] to exit the serial monitor.

### 3. Wi-Fi and Backend Configuration
- **First-Boot Web Portal**: The ESP32-S3 hosts a setup portal. With no saved Wi-Fi network, it starts in setup-only mode:
  - **Hotspot SSID**: `Visualec-Setup` (Open network, no password required)
  - **Portal Web Interface**: `http://192.168.4.1/`
  - Enter `<your-2.4-GHz-SSID>`, its password (leave blank only for an open network), and the Backend WebSocket URL (`ws://<laptop-ip>:8000/ws/edge`). Enter the shared device token. Credentials are saved to NVS and persist across reboots.
- **No default router credentials.** Save your settings and let the device reboot. Previously provisioned devices keep their settings; re-enter the password after rotating it. The setup hotspot is open, so provision only in a controlled environment. Build a fresh firmware image from source rather than flashing an older build.

## Train and deploy the edge model

Follow [ml/README.md](ml/README.md). Only physical C270 sessions are accepted. YOLOv8n is the offline person-only teacher; it is never the production runtime detector. Packaging records hashes, real-data provenance, dimensions, quantization details, quality results, and tool versions. Deployment refuses an artifact that exceeds 1 MB, lacks real-frame provenance, retains under 90% teacher recall, loses over three mAP50 points after INT8 quantization, or fails SHA-256 verification.

The release image is in `firmware/visualec_edge_espidf`; build it using ESP-IDF 5.3+ after a verified `.espdl` exists. The Arduino firmware remains only as an acknowledged HTTP relay rollback image.

## Control semantics

Priority is fixed on the ESP32:

1. latched emergency stop
2. stale camera/link safe-off
3. temporary manual override
4. automatic raw occupancy

Activation and deactivation use monotonic device time and are applied exactly once. Manual OFF returns to automatic after the activation delay; manual ON returns after the deactivation delay. Missing occupancy freezes new ON decisions immediately and forces automatic relays OFF after the 30-second camera-loss timeout.

## Measured edge performance & recent updates

### Sub-200 ms ESP32-S3 pipeline

Measured against physical device `visualec_esp32s3_1` (see [firmware/visualec_edge_espidf/README.md](firmware/visualec_edge_espidf/README.md) and [reports/visualec-quantization-energy/artifact.json](reports/visualec-quantization-energy/artifact.json)):

- **End-to-end round-trip latency:** **299 ms → ~148 ms** (`-151 ms`, passing the `≤ 200 ms` p95 acceptance gate)
- **ESP-DL INT8 inference:** **126 ms** (**8 FPS** compute capacity) on `288×160` RGB565 keyframes (`92,160 B`) with **0 protocol errors**
- **Quantized artifact footprint:** **435,440 bytes** (`435 KB`, **20.76%** of the 2 MiB model partition; **25%** of FP32 scalar storage)
- **Hardware & transport optimizations:** ESP32-S3 ROM hardware CRC32 (`~40 ms` → `~1.2 ms`), preallocated Octal PSRAM ping-pong buffers, 32 KB WebSocket buffering, dual-core pinning (Core 0 network I/O, Core 1 `edge_inference`), zero-allocation JSON serialization, OpenCV BGR565 SIMD conversion, and `TCP_NODELAY`

### Recent changes

- **Explicit Wi-Fi provisioning (`#6`):** Removed hardcoded default router credentials from both `firmware/visualec_edge_espidf` and `firmware/visualec_esp32_s3` and cleaned out obsolete prebuilt firmware artifacts; unprovisioned boards start in `Visualec-Setup` portal mode (`http://192.168.4.1/`).
- **Frontend ESLint tooling (`#5`):** Added [frontend/eslint.config.js](frontend/eslint.config.js) and ESLint devDependencies so `npm run lint` validates the TypeScript + React codebase.
- **CodeRabbit V3 review rules & license:** Added stack-specific instructions under `.coderabbit/instructions/` (`python.md`, `web-js-ts.md`, `web-html.md`, `firmware.md`) and [LICENSE.txt](LICENSE.txt).
- **Launch & explainer media:** Added the 20 s launch video ([brag/brag.mp4](brag/brag.mp4)), inline animated WebP preview ([brag/brag.webp](brag/brag.webp)), poster ([brag/brag.jpg](brag/brag.jpg)), and 72 s animated explainer ([PPT'S/Visualec_Animated_Explainer.mp4](PPT'S/Visualec_Animated_Explainer.mp4)).

## Verification

```powershell
backend\.venv\Scripts\python.exe -m pytest backend/tests -q
cd frontend
npm test
npm run lint
npm run build
```

Software tests validate the protocol, CRC, geometry restoration, tracking, revisions, and 15-event limit. Performance claims must be produced by `scripts/benchmark_edge.py` using the physical C270, physical N16R8, and recorded device packets. See the [testing guide](docs/testing-guide.md).

## Safety

Use low-voltage loads during development. Do not place mains voltage on a breadboard or exposed relay module. Mains installation requires a correctly rated enclosed relay/contactor assembly, protection, isolation, strain relief, and a qualified electrician.

## License

VISUALEC — AI-Powered Vision-Based Adaptive Grid Energy Management System

Copyright (c) 2026. All Rights Reserved.

The original source code, documentation, system designs, firmware, and associated materials developed for Visualec are proprietary unless otherwise expressly licensed.

No permission is granted to reproduce, modify, distribute, sublicense, sell, or commercially exploit these original materials without prior written authorization from the applicable rights holder.

No express patent license is granted under this notice. All applicable intellectual property rights are reserved.

Third-party software, libraries, models, and dependencies remain subject to their respective licenses.
