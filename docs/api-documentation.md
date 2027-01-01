# API documentation

Interactive OpenAPI documentation is generated at `/docs`; the schema is at `/openapi.json`.

| Category | Endpoints |
|---|---|
| Camera | `GET /api/camera/devices`, `GET /status`, `POST /start`, `POST /stop`, `POST /select`, `GET /frame`, `GET /stream` |
| Detection | `GET /api/detection/status`, `POST /start`, `POST /stop`, `PUT /settings`, `GET /latest` |
| Edge | `GET /api/edge/status`, `GET /api/edge/measurements?after=0`, `POST /api/edge/sync-config` |
| Zones | `GET/POST/PUT /api/zones`, `PUT/DELETE /api/zones/{id}`, `POST /api/zones/reset-default` |
| Relays | `GET /api/relays`, `POST /{id}/on|off|toggle`, `POST /{id}/override`, `POST /all-off`, `POST /test` |
| Analytics | `GET /api/analytics/summary|occupancy|energy|events|export` |
| System | `GET /api/system/health|status|logs`, `POST /emergency-stop`, `POST /reset` |
| Settings | `GET/PUT /api/settings` |

Browser clients connect to `/ws` for `system_update` state. The ESP connects to `/ws/edge`. The first device message must be `hello`; configuration is revisioned, and stale revisions are ignored. Device acknowledgements are correlated by command ID and are returned to REST callers only after GPIO application.

The binary keyframe format is implemented and tested in `backend/app/services/edge_protocol.py`. JSON boxes use edge-input coordinates and are restored to the original camera coordinates using the recorded letterbox transform.

## Edge and dashboard behavior

The edge device supplies `X-Device-Token` during connection. The backend accepts a legacy query token for compatibility. Empty and example tokens are rejected. Configure the same token on both ends. After hello, the host synchronizes the configuration. A disconnected device receives current settings at the next handshake. A sync request returns 503 while the device is unavailable.

PUT /api/zones validates the full set of existing IDs and saves layout edits in a single transaction. Adding, deleting or resetting zones takes effect independently. Zone IDs occupy slots 1 through 8. A mapping must refer to a configured relay, with no duplicate IDs. A reset restores the three default zones while preserving relay configuration. Manual mode temporarily disables automatic relay mappings on the ESP32. Timed overrides still expire. Switching to automatic mode restores the saved mappings.

Energy estimates use acknowledged transitions and rated wattage. Each circuit enters the baseline at its first known state. Between reports its last known state is assumed to continue, including during telemetry gaps. The summary endpoint provides 24 hourly, 7 daily or 30 daily buckets for daily, weekly or monthly views. An empty history means no estimate is available.

## Frame measurements

The measurements endpoint returns up to 128 recent accepted frames after a completion sequence number. Each entry contains sequence, frame ID, inference time and round-trip time. No images are retained in this history. Save the initial session ID and completed frame count, then pass the previous count as `after` on each poll. Restart a measurement if the session changes, readiness drops, or a sequence gap occurs. Host monotonic timestamps are comparable within one session only.

The live inference rate uses completed frames over a rolling interval. The benchmark reports `inference_fps` across the entire test duration. This replaces `inference_fps_median`, which previously sampled the reciprocal of the last inference duration.
