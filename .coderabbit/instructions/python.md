---
id: python
paths:
  - "backend/**/*.py"
  - "ml/**/*.py"
  - "scripts/**/*.py"
---
- Never hardcode API keys, `EDGE_DEVICE_TOKEN`s, Wi-Fi passwords, or log auth headers/tokens.
- Preserve the hardware-only contract: never fabricate camera frames, detections, or telemetry when physical hardware is offline.
- Always set explicit request/socket timeouts and handle HTTP, OpenCV capture, WebSocket, and SQLite/SQLAlchemy errors cleanly.
- Ensure modules work under both package imports and direct script execution where applicable (`backend/run_phase1.py`, `ml/*.py`, `scripts/*.py`).
- Validate dictionary keys, list bounds, normalized zone geometry (`[0, 1]`), and `None` inputs before indexing or transforming (avoid `KeyError`, `IndexError`, `AttributeError`).

