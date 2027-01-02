# Visualec — `/brag-slim` Launch Video Plan (v2)

## Source Answers

- **What is it?** Visualec is a physical-hardware edge-vision controller that pairs a Logitech C270 camera, an ESP32-S3 N16R8 running ESP-DL INT8 person detection, and a 4-tier NVS-latched relay priority stack to manage room loads in real time.
- **Who is it for, and what does it do for them?** Embedded engineers, hardware builders, and lab tinkerers who want occupancy-driven relay switching backed by real on-device inference and deterministic microcontroller safety — not cloud lag, fake frames, or silent laptop fallbacks.
- **What sets it apart?** Strict physical-hardware honesty (no generated frames, no simulated detections, no silent laptop fallback), a measured **299 ms → ~148 ms** end-to-end round-trip pipeline, a redesigned **Dark Graphite & Signal Mint** command center (`Space Grotesk` + `JetBrains Mono`), multi-load **Zone Studio** (up to 4 configurable ESP32 relay channels with GPIO CRUD), and explicit **`Visualec-Setup`** Wi-Fi provisioning with zero hardcoded credentials.
- **Most impressive claim?** On physical device `visualec_esp32s3_1`, Visualec cut end-to-end round-trip vision latency from **299 ms to ~148 ms (-151 ms)** — beating the **≤ 200 ms** p95 SLA gate — with **126 ms** ESP-DL INT8 inference (**8 FPS** compute capacity), **~1.2 ms** hardware ROM CRC32 on `92,160 B` RGB565 frames, a **435 KB** `.espdl` model (**20.76%** of 2 MiB; **25%** of FP32 scalar storage), and **0 protocol errors**.
- **Visual hook?** Matte-carbon hardware macro plate slamming straight into **"Real silicon. Zero fake frames."** with crisp mint/teal rim light and the `C270 24 FPS → VEC1 RGB565 → GPIO 4 / 5 / 6` hardware chain.
- **Real UI & flow shown?** Built directly on `frontend/src/styles.css` (exact CSS variables, fonts, and classes: `.app-shell`, `.sidebar`, `.workspace-card`, `.metrics-grid.kpi-row-3`, `.hero-grid`, `.camera-panel`, `.live-summary`, `.load-meter`, `.zone-card`, `.zone-tile`, `.panel-hero`, `.analytics-multi-grid.bento-2-1`, `.editor-layout`, `.zone-resize-handle`, `.load-editor-card`, `.safety-alert-banner`, `.priority-tier-badge`):
  1. **Entry:** Redesigned Dark Graphite & Signal Mint `Energy command center` booting online with `visualec-esp32-s3` sidebar workspace card, 3-KPI real telemetry row, 2:1 camera + adaptive rated-load hero split, and `Z01–Z03` relay tiles.
  2. **Key action 1:** 5-stage `VEC1` hardware pipeline + Analytics-style hatched-teal/solid-mint bento cards showing measured **299 ms → ~148 ms** latency vs the 200 ms SLA gate and **FP32 → INT16 → INT8** scalar storage (**435 KB .espdl**).
  3. **Key action 2:** Updated multi-load `Zone studio` — cursor drags `Zone 1`'s SE `.zone-resize-handle`, opens/assigns a 4th relay channel (`Desk Lamp · GPIO 7`, `Hardware loads (4/4)`), updating the live canvas pill to **`2 loads · 18W`**, then clicks **Save layout**.
  4. **Result:** 4-tier hardware safety stack locking down on exact beats (**Tier 4** Auto → **Tier 3** Manual Override → **Tier 2** Safe-OFF 30 s → **Tier 1** Emergency Stop · NVS Latched) + explicit **`Visualec-Setup` (`192.168.4.1`)** provisioning callout.
- **Tone:** Sleek editorial hardware telemetry launch — restrained carbon-and-mint precision, punchy cuts, mechanical relay foley, zero generic SaaS fluff.
- **One-line share caption:** *Visualec just got a ground-up Dark Graphite command center and multi-load Zone Studio — still pure physical hardware: Logitech C270, ESP32-S3 N16R8, INT8 ESP-DL in 126 ms, ~148 ms round-trip, 0 protocol errors, and a 4-tier NVS-latched relay stack.*

## Privacy, Honesty & Safety Check

- **Excluded secrets/PII:** All `.env` files, device tokens, internal IPs, database rows, and credentials are excluded from plan, video, and share copy.
- **Data provenance:** Every metric is verified directly from `reports/visualec-quantization-energy/artifact.json`, `firmware/visualec_edge_espidf/README.md`, and `docs/wiring-guide.md`:
  - Latency: `299 ms → ~148 ms` (`-151 ms`, `PASS ≤ 200 ms`)
  - Inference: `126 ms` ESP-DL INT8 (`8 FPS` compute capacity)
  - ROM CRC32: `~40 ms → ~1.2 ms` on `92,160 B` RGB565 (`288×160`, `+28 B` header = `92,188 B`)
  - Quantized model: `435,440 B` (`435 KB`, `20.76%` of 2 MiB model partition; `25%` of FP32 scalar storage)
  - Memory & transport: `4.37 MiB` free PSRAM (last retained runtime metric), `32 KB` WebSocket buffer, zero-alloc JSON (`< 0.1 ms`), `0` protocol errors
  - Relay defaults (ESP-IDF): **`GPIO 4 / 5 / 6`** (Active-LOW), configurable up to **4 channels** in Zone Studio (`GPIO 7` next default candidate pin)
  - Provisioning: `Visualec-Setup` (`http://192.168.4.1/`), no hardcoded Wi-Fi credentials
  - Safety timeout: `30 s` Safe-OFF watchdog, NVS-latched Tier 1 E-Stop
- **No unmeasured energy claims:** Board-level joules and building-level kWh/₹ savings are not watt-meter measured, so no fabricated kWh or ₹ savings figures appear anywhere in the video or copy. Dashboard KPIs display real hardware telemetry only, and the lab room imagery is explicitly labeled `ILLUSTRATIVE ROOM PREVIEW · ESP-DL INT8`.

## Technical Spec

- **Deliverables (in-place replacement):** `brag/brag.mp4`, `brag/brag.webp` (compact animated WebP preview for GitHub README inline playback), `brag/brag.jpg` (poster & baked frame 0), `brag/share-copy.txt`, `brag/brag-plan.md`. Intermediates stay in gitignored `brag/work/`.
- **Format (MP4):** Landscape `1920 × 1080`, `30 fps`, H.264 (`yuv420p`) + AAC stereo (`48 kHz`).
- **Format (Animated WebP):** `960 × 540`, `12 fps`, `libwebp` looping (`-loop 0 -an`), target `< 4 MB`.
- **Duration:** **20.0 s** (`600 frames`, exact **40 beats / 10 bars @ 120 BPM** — `0.5 s` = `15 frames` per beat).
- **Music & SFX:** Single-grid **E minor** electronic telemetry score (`120 BPM`) — warm analog sub pulse, crisp sidechained kick, filtered glass FM arps, key-matched cut whooshes, Omron micro-switch clicks, electromechanical relay snaps, and triple solenoid E-Stop latch drop, mixed smoothly to `-1.0 dBFS` peak.

## Visual Identity (from updated `frontend/src/styles.css`)

- **Fonts:** `Space Grotesk` (400/500/600/700) & `JetBrains Mono` (400/500/600)
- **Palette:**
  - Carbon Canvas: `#0F1110` · Graphite Surface: `#171A18` · Elevated Tile: `#212624`
  - Inset Sidebar: `#141716` · Focal Hero Card: `#121614` (border `rgba(110, 231, 168, 0.24)`)
  - Primary Text: `#EDF2EF` · Secondary: `#C9D2CD` · Muted: `#98A49D`
  - Accents: Signal Mint `#6EE7A8` · Teal `#5EC8D8` · Amber `#F2C166` · Coral/Danger `#F28F8F` / `#C9444C`

## Storyboard (120 BPM — 1 beat = 0.5 s = 15 frames)

| # | Scene | Time (s) | Beats | Frames | Visuals & Motion | Read-Time Check |
|---|---|---|---|---|---|---|
| 1 | **Hook — Hardware First** | 0.0–3.0 | 0–6 | 0–89 | Carbon macro hardware plate (`hero_board.png`) with slow push-in (`1.04 → 1.00`). Eyebrow pill `ESP32-S3 N16R8 · ESP-DL INT8`. Huge `Space Grotesk` 700 headline: **"Real silicon. Zero fake frames."** Signal chain pills: `C270 24 FPS` → `VEC1 RGB565` → `GPIO 4 / 5 / 6`. Floating hardware callout pins lock onto RF shield & relay terminals. Exit `2.72–3.00 s`. | 5 words settled `2.17 s` (`0.43 s/word`) |
| 2 | **Reveal — Command Center** | 3.0–6.5 | 6–13 | 90–194 | Redesigned `.app-shell` dashboard slides cleanly in (`sidebar` + `visualec-esp32-s3` workspace card + 3-KPI strip: `148 ms`, `126 ms`, `0`). 2:1 `.hero-grid`: left `.camera-panel` with `room_studio.png`, `Zone 1 · Occupied` box + optical-flow trail + `24.0 FPS` / `1 person`; right `.live-summary` focal card (`9 W` active rated load of `27 W`, hatched mint `.load-meter`, `1 / 3 zones`, `Tier 4`). Bottom `Z01–Z03` `.zone-card` row. Exit `6.22–6.50 s`. | 4-word header settled `2.67 s` (`0.67 s/word`) |
| 3 | **Highlight 1 — Sub-200 ms Pipeline** | 6.5–10.5 | 13–21 | 195–314 | 5-stage `VEC1` flow animates a RGB565 packet (`288×160 · 92,160 B`) end-to-end: `C270` → `ROM CRC32` → `PSRAM` → `Core 1 INT8` → `GPIO 4/5/6`. Below, Analytics `.analytics-multi-grid.bento-2-1`: hatched-teal/solid-mint latency bar comparison (**Baseline 299 ms → Optimized ~148 ms**, `−151 ms`, `200 ms SLA gate`) + INT8 scalar storage chart (**FP32 100% → INT16 50% → INT8 25%**, `435 KB .espdl · 20.76%`). 4 `.metric-card` chips: `ROM CRC32 ~1.2 ms`, `32 KB WS Buffer`, `4.37 MiB PSRAM`, `Zero-Alloc JSON`. Exit `10.22–10.50 s`. | 5-word headline settled `3.17 s` (`0.63 s/word`) |
| 4 | **Highlight 2 — Multi-Load Zone Studio** | 10.5–14.5 | 21–29 | 315–434 | Real `.editor-layout` (`Zone studio` + `Distribute evenly` + `Hardware loads (3/4 → 4/4)` + multi-load checkboxes). Animated cursor drags `Zone 1` SE `.zone-resize-handle` to frame Desk 1, toggles **`Desk Lamp · GPIO 7`** on (updating canvas badge to `2 loads · 18W`), and clicks **Save layout** with relay clack + mint banner `"Layout and load assignments saved."`. Exit `14.22–14.50 s`. | 4-word headline settled `3.17 s` (`0.79 s/word`) |
| 5 | **Highlight 3 — 4-Tier Safety & Provisioning** | 14.5–17.5 | 29–35 | 435–524 | Macro enclosure plate (`relay_array.png`) with carbon scrim. Floating `.priority-tier-badge` & `.safety-alert-banner` stack snaps in on beats: **Tier 4** Auto → **Tier 3** Manual Override → **Tier 2** Safe-OFF `30 s` → **Tier 1** Emergency Stop · NVS Latched (red LED glow + triple relay drop-out). Bottom pill highlights **`Visualec-Setup` (`192.168.4.1`) · Explicit Wi-Fi provisioning**. Exit `17.22–17.50 s`. | 4-word headline settled `2.17 s` (`0.54 s/word`) |
| 6 | **Punchline & Outro** | 17.5–20.0 | 35–40 | 525–599 | Clean `#0F1110` Carbon canvas with subtle teal/mint glow. Crisp `visualec-logo.svg` badge + `visualec` wordmark (`ADAPTIVE GRID CONTROL`). Punchline: **"Real hardware. Measured latency. Zero fallbacks."** Mono footer: `ESP-IDF 5.3+ · ESP-DL INT8 · FastAPI · React`. Holds cleanly to `20.0 s`. | 6 words settled `2.05 s` (`0.34 s/word`) |

## Poster (`brag.jpg` & Frame 0)

- Selected from the strongest *settled* frame after visual QA of all stills (candidate: Scene 2 settled `5.20 s` showing the redesigned Dark Graphite & Signal Mint command center with live zone overlay). Replaced directly into frame 0 of `brag.mp4` without adding a frame so total duration remains exactly `20.000 s` (`600 frames`) with exact audio sync.
