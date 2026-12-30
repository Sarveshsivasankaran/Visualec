# Visualec — `/brag-slim` Launch Video Plan

## Source Answers

- **What is it?** Visualec is a physical-hardware edge-vision controller that pairs a Logitech C270 camera, an ESP32-S3 N16R8 running INT8 ESP-DL person detection, and a 4-tier fail-safe relay stack to manage room loads in real time.
- **Who is it for, and what does it do for them?** Embedded engineers, hardware builders, and facilities tinkerers who want occupancy-driven relay control backed by real on-device inference and deterministic microcontroller safety — not cloud lag or silent laptop fallbacks.
- **What sets it apart?** Strict physical-hardware honesty (no generated frames, no simulated detections, no silent laptop fallback — if the ESP32-S3 disconnects, inference reports unavailable), an optimized **299 ms → ~148 ms** end-to-end round-trip pipeline, and monotonic relay priority enforced directly on the ESP32-S3.
- **Most impressive claim?** On physical device `visualec_esp32s3_1`, Visualec cut round-trip vision latency from **299 ms to ~148 ms (-151 ms)** — beating the **≤ 200 ms** p95 SLA gate — with **126 ms** ESP-DL INT8 inference (**8 FPS** compute capacity), **~1.2 ms** hardware ROM CRC32 on 92,160-byte RGB565 frames, a **435 KB** `.espdl` model (25% of FP32 scalar storage), and **0 protocol errors**.
- **Visual hook?** Dark-slate command center slamming straight into **"No cloud. No fake frames."** with the `VEC1` hardware telemetry badge, snapping cleanly into the glowing **Visualec** Energy command center.
- **Real UI & flow shown?** Built directly from `frontend/src/styles.css` (exact tokens, fonts, and component classes: `.app-shell`, `.sidebar`, `.brand`, `.topbar`, `.status-pill`, `.camera-panel`, `.live-summary`, `.zone-card`, `.metric-card`, `.editor-layout`, `.zone-resize-handle`, `.safety-alert-banner`, `.priority-tier-badge`):
  1. **Entry:** Live `Energy command center` booting online with optical-flow zone overlay schematic (explicitly schematic, never pretending to be fake webcam footage).
  2. **Key action 1:** `VEC1` RGB565 packet flowing across the 5-stage pipeline + measured `299 ms → 148 ms` latency breakdown.
  3. **Key action 2:** `Zone studio` simulated cursor dragging & resizing `Zone 1` via its 8 real handles, lighting up `Relay 1 · ON`.
  4. **Result:** 4-tier safety priority cascade locking down from Tier 4 Auto → Tier 3 Manual Override → Tier 2 Safe-OFF (30 s timeout) → Tier 1 Emergency Stop (NVS latched).
- **Tone:** Crisp cinematic engineering launch — dark-telemetry precision, punchy cuts, confident restraint, zero generic SaaS fluff.
- **One-line share caption:** *Visualec turns a Logitech C270, an ESP32-S3 N16R8, and three relays into a real-time room energy controller — INT8 ESP-DL inference in 126 ms, ~148 ms round-trip, zero fake frames, and NVS-latched hardware safety.*

## Privacy, Honesty & Safety Check

- **Excluded secrets/PII:** All `.env` files, tokens, internal IPs, database rows, and the default fallback Wi-Fi credentials in `README.md` are excluded from plan, video, and copy.
- **Data provenance:** Every metric shown comes directly from the repo (`reports/visualec-quantization-energy/artifact.json` and `firmware/visualec_edge_espidf/README.md`): `299 ms → ~148 ms`, `~40 ms → ~1.2 ms` ROM CRC32, `126 ms` INT8 inference, `8 FPS`, `435 KB` `.espdl` (20.76% of 2 MiB), `25%` of FP32 scalar storage, `288×160` RGB565 (`92,160 B`), `0` protocol errors, `4.58 MB` free PSRAM, `30 s` Safe-OFF timeout, `GPIO 4 / 5 / 18`.
- **No unmeasured energy claims:** Per `reports/visualec-quantization-energy/artifact.json`, board-level joules and building-level kWh/cost savings are not measured with a power meter, so no fabricated kWh or ₹ savings figures are displayed.
- **Illustrative UI labels:** `Zone 1`, `Zone 2`, `Zone 3`, and the vector room-tracking schematic are clearly labeled architectural representations of the live product interface.

## Technical Spec

- **Output directory:** `brag/` (`brag/brag.mp4`, `brag/brag.jpg`, `brag/share-copy.txt`, `brag/brag-plan.md`, intermediates in `brag/work/`).
- **Format:** Landscape `1920 × 1080`, `30 fps`, H.264 (`yuv420p`) + AAC stereo (`48 kHz`).
- **Duration:** **20.0 s** (`600 frames`, exact **40 beats / 10 bars @ 120 BPM** — `0.5 s` = `15 frames` per beat).
- **Music & SFX:** Single-grid D minor electronic telemetry score (`120 BPM`), warm analog pulse bass, restrained crisp hi-hats, soft glass pluck arps, and key-matched UI/cut SFX (sub thump, filtered whoosh, crisp click, latch lock) mixed softly beneath the music.

## Visual Identity (from `frontend/src/styles.css`)

- **Fonts:** `Manrope` (400/500/600/700/800) & `DM Mono` (400/500)
- **Palette:**
  - Background: `#07111f` with `#0d3550` top-right radial glow
  - Panel: `#0d1928` (`linear-gradient(145deg, #0e1b2a, #0b1725)`), Border: `#1f3044`
  - Muted: `#7f8fa5`, Primary Text: `#e8f0fa`
  - Accents: Cyan `#22d3ee`, Mint `#57f2b7`, Green `#34d399`, Amber `#f59e0b`, Red `#fb4e65`

## Storyboard (120 BPM — 1 beat = 0.5 s = 15 frames)

| # | Scene | Time (s) | Beats | Frames | Visuals & Motion | Read-Time Check |
|---|---|---|---|---|---|---|
| 1 | **Hook** | 0.0–3.0 | 0–6 | 0–89 | Deep `#07111f` grid & subtle `VEC1` hex stream. Huge `Manrope` 800 headline lands by 0.6 s: **"No cloud. No fake frames."** Cyan/mint pill below: `C270 → ESP32-S3 N16R8 → RELAY GPIO`. Bottom-left live telemetry badge flashes `REAL HARDWARE ONLY`. Staggered exit at 2.75–3.0 s. | 5 words settled for 2.15 s (~0.43 s/word) |
| 2 | **Reveal — Command Center** | 3.0–6.5 | 6–13 | 90–194 | Real Visualec `.app-shell` dashboard slides cleanly in (`sidebar` + `topbar` + `hero-grid`). Vector room-tracking schematic inside `.camera-panel` shows a person silhouette entering `Zone 1` with bounding box, optical-flow trail, `24.0 FPS` / `1 person` badges. Right `.live-summary` card pulses `126 ms`, `148 ms ✓`, `1 / 3 zones`, `Tier 4`. Three `.zone-card` items sit below. Staggered exit at 6.2–6.5 s. | Short dashboard labels + callout **"Visualec — edge-vision room control"** settled 2.5 s |
| 3 | **Highlight 1 — Sub-200 ms Pipeline** | 6.5–11.0 | 13–22 | 195–329 | 5-node hardware flow animates a glowing `VEC1` RGB565 packet (`288×160 · 92,160 B`) end-to-end: `C270 24 FPS` → `VEC1 + CRC32` → `ESP32-S3 INT8` → `Tracker` → `GPIO 4/5/18`. Below, real latency race bars animate: **Baseline 299 ms** vs **Optimized ~148 ms** (`-151 ms`, `PASS ≤ 200 ms SLA` marker line!). 4 `.metric-card` chips pop in: `ROM CRC32: ~1.2 ms`, `INT8: 126 ms (8 FPS)`, `435 KB .espdl`, `0 protocol errors`. Staggered exit at 10.7–11.0 s. | Headline **"Half the latency. On the chip."** + data settled >3.0 s |
| 4 | **Highlight 2 — Zone Studio** | 11.0–14.5 | 22–29 | 330–434 | Real `.editor-layout` (`Zone studio` + `.editor-canvas` + `.inspector`). Animated cursor glides to `Zone 1`, grabs the SE `.zone-resize-handle`, drags smoothly to frame the desk area, then clicks **Save layout**. Right inspector flashes saved green and `Zone 1` toggles **Occupied · Relay 1 ON (GPIO 4)**. Staggered exit at 14.2–14.5 s. | Headline **"Draw zones. Drive relays."** settled 2.7 s |
| 5 | **Highlight 3 — 4-Tier Safety** | 14.5–17.5 | 29–35 | 435–524 | Tight stack of real `.priority-tier-badge` & `.safety-alert-banner` states snapping in on half-bars: **Tier 4** Auto Occupancy (`good`) → **Tier 3** Manual Override (`warn`) → **Tier 2** Safe-OFF 30 s (`warn` banner) → **Tier 1** Emergency Stop · NVS Latched (`danger` banner locking relays OFF). | Headline **"4-tier safety on the chip."** settled 2.4 s |
| 6 | **Punchline & Outro** | 17.5–20.0 | 35–40 | 525–599 | Background clears to `#07111f` radial glow. Glowing cyan-mint `.brand` lightning emblem scales in with `visualec` wordmark & `ADAPTIVE GRID CONTROL`. Punchline: **"Physical hardware. Measured latency. Zero fallbacks."** Mono footer: `ESP-IDF 5.3+ · ESP-DL INT8 · FastAPI · React`. | 6 words settled 2.1 s (~0.35 s/word) |

## Poster (`brag.jpg` & Frame 0)

- Selected from the strongest *settled* frame after reviewing all scene stills (target: **Scene 2 settled ~5.2 s** or **Scene 3 settled ~9.8 s**). Replaced into frame 0 of `brag.mp4` without adding a frame so total duration remains exactly `20.000 s` (`600 frames`) and audio stays locked to frame 0.
