---
id: firmware
paths:
  - "firmware/visualec_esp32_s3/**/*.ino"
  - "firmware/visualec_edge_espidf/main/**/*.c"
  - "firmware/visualec_edge_espidf/main/**/*.cpp"
  - "firmware/visualec_edge_espidf/main/**/*.h"
  - "firmware/visualec_edge_espidf/main/**/*.hpp"
  - "firmware/visualec_edge_espidf/components/**/*.c"
  - "firmware/visualec_edge_espidf/components/**/*.cpp"
  - "firmware/visualec_edge_espidf/components/**/*.h"
  - "firmware/visualec_edge_espidf/components/**/*.hpp"
---
- Flag hardcoded Wi-Fi passwords, API keys, or `EDGE_DEVICE_TOKEN`s; require NVS/runtime provisioning or a gitignored `secrets.h` paired with `secrets.example.h`.
- Preserve ESP32 priority semantics (latched emergency stop > stale camera/link safe-off > temporary manual override > automatic occupancy) and monotonic timer checks.
- Handle disconnected Wi-Fi/WebSocket states, CRC/frame errors, relay acknowledgement timeouts, and ESP32-S3 heap/PSRAM/watchdog limits cleanly.

