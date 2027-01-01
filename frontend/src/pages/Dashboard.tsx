import { useState } from "react";
import {
  Camera,
  CameraOff,
  Clock3,
  Cpu,
  Gauge,
  IndianRupee,
  Leaf,
  Power,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Timer,
  TriangleAlert,
  Users,
  Wifi,
  Zap,
} from "lucide-react";
import { apiBase, errorMessage, request } from "../api";
import MetricCard from "../components/MetricCard";
import StatusPill from "../components/StatusPill";
import { Relay, SystemState, ZoneState } from "../types";

function formatDuration(seconds: number) {
  const safe = Number.isFinite(seconds) && seconds > 0 ? seconds : 0;
  const minutes = Math.floor(safe / 60);
  return minutes ? `${minutes}m ${Math.floor(safe % 60)}s` : `${Math.floor(safe)}s`;
}

type ZoneProps = { zone: ZoneState; state: SystemState };

function RelayControl({ zone, state, relay }: ZoneProps & { relay: Relay }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function setRelay(on: boolean) {
    setError("");
    setBusy(true);
    try {
      await request(`/api/relays/${relay.id}/override`, {
        method: "POST",
        body: JSON.stringify({ state: on }),
      });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  let tierLabel = "Tier 4: Standby";
  let tierTone: "good" | "warn" | "danger" | "neutral" = "neutral";
  let stateDescription = "Standby · debounce active";

  if (state.emergency) {
    tierLabel = "Tier 1: E-Stop";
    tierTone = "danger";
    stateDescription = "Emergency stop requested";
  } else if (!state.esp32.connected) {
    tierLabel = "Tier 2: Offline";
    tierTone = "danger";
    stateDescription = "Controller offline · Last known state";
  } else if (relay.manual_override) {
    const remaining = Math.ceil(relay.manual_override_remaining_seconds ?? 0);
    tierLabel = `Tier 3: Override (${remaining}s)`;
    tierTone = "warn";
    stateDescription = `Manual override · Auto-revert in ${remaining}s`;
  } else if (state.mode === "manual" || !zone.auto_control_enabled) {
    tierLabel = "Manual control";
    stateDescription = "Automatic switching disabled";
  } else if (relay.state === "on") {
    tierLabel = "Tier 4: Auto Active";
    tierTone = "good";
    stateDescription = "Relay on";
  } else if (zone.raw_occupied) {
    tierLabel = "Tier 4: Debouncing";
    tierTone = "warn";
    stateDescription = "Temporal tracking · Awaiting activation debounce";
  }

  const isRelayOn = relay.state === "on";
  const controlsDisabled = busy || !state.esp32.connected || state.emergency;

  return (
    <>
      {error && <p className="inline-error appliance-error" role="alert">{error}</p>}
      <div className="appliance-row">
        <div className="appliance-meta">
          <span className={`power-icon ${isRelayOn ? "on" : ""} ${state.emergency ? "danger" : ""}`}>
            <Power size={15} />
          </span>
          <div className="appliance-info">
            <div className="appliance-title">
              <strong>{relay.name}</strong>
              {Number.isFinite(relay.rated_wattage) && relay.rated_wattage > 0 ? (
                <span className="wattage-tag">{relay.rated_wattage}W</span>
              ) : null}
            </div>
            <span className={`priority-tier-badge tone-${tierTone}`}>{tierLabel}</span>
            <small>{stateDescription}</small>
          </div>
        </div>

        <div className="segmented">
          <button
            type="button"
            disabled={controlsDisabled}
            className={isRelayOn ? "selected" : ""}
            aria-label={`Turn ${relay.name} on`}
            onClick={() => setRelay(true)}
            title={
              state.emergency
                ? "Locked by Emergency Stop"
                : !state.esp32.connected
                  ? "Locked: Controller offline"
                  : "Force Relay ON"
            }
          >
            On
          </button>
          <button
            type="button"
            disabled={controlsDisabled}
            className={relay.state === "off" ? "selected" : ""}
            aria-label={`Turn ${relay.name} off`}
            onClick={() => setRelay(false)}
            title={
              state.emergency
                ? "Locked by Emergency Stop"
                : !state.esp32.connected
                  ? "Locked: Controller offline"
                  : "Force Relay OFF"
            }
          >
            Off
          </button>
        </div>
      </div>
    </>
  );
}

function ZoneCard({ zone, state }: ZoneProps) {
  const relays = state.relays.filter(item => zone.relay_ids.includes(item.id));
  const watts = relays.reduce((sum, item) => sum + item.rated_wattage, 0);
  const zoneTag = `Z${String(zone.id).padStart(2, "0")}`;

  return (
    <article
      className={`zone-card ${zone.occupied ? "occupied" : ""} ${state.emergency ? "emergency-locked" : ""}`}
    >
      <div className="zone-head">
        <div className="zone-tile" aria-hidden="true">
          {zoneTag}
          <span className="zone-tile-accent" style={{ background: zone.colour }} />
        </div>
        <div className="zone-head-info">
          <p>{zone.name}</p>
          <strong>{zone.occupied ? "Occupied" : zone.raw_occupied ? "Confirming…" : "Vacant"}</strong>
        </div>
        <div className="zone-head-badges">
          <span className="people-count" title={`${zone.people_count} person(s) detected`}>
            <Users size={13} />
            {zone.people_count}
          </span>
        </div>
      </div>

      <div className="zone-stats">
        <span><Clock3 size={13} /> {formatDuration(zone.occupancy_duration_seconds)}</span>
        <span><Radio size={13} /> {relays.length === 1 ? "1 relay" : `${relays.length} relays`}</span>
        {watts > 0 && <span><Zap size={13} /> {watts}W rated</span>}
      </div>

      <div className="relay-stack">
        {relays.length ? (
          relays.map(relay => <RelayControl key={relay.id} relay={relay} zone={zone} state={state} />)
        ) : (
          <p className="zone-empty-note">No relay assigned. Choose one in Zone Studio.</p>
        )}
      </div>
    </article>
  );
}

export default function Dashboard({ state: telemetry, connected }: { state: SystemState; connected: boolean }) {
  const [cameraBusy, setCameraBusy] = useState(false);
  const [emergencyBusy, setEmergencyBusy] = useState(false);
  const [error, setError] = useState("");
  const state: SystemState = connected
    ? telemetry
    : {
        ...telemetry,
        esp32: { connected: false },
        edge: { ...telemetry.edge, connected: false },
        camera: { ...telemetry.camera, connected: false, error: "Waiting for live telemetry" },
      };
  const energy = state.energy;
  const capacity = state.relays.reduce((sum, relay) => sum + relay.rated_wattage, 0);
  const currentWatts = Number.isFinite(energy?.current_power_watts) ? energy!.current_power_watts : 0;
  const loadPct = capacity > 0 ? Math.min(100, Math.round((currentWatts * 100) / capacity)) : 0;

  async function toggleCamera() {
    if (!connected || cameraBusy) return;
    setCameraBusy(true);
    setError("");
    try {
      await request(state.camera.running ? "/api/camera/stop" : "/api/camera/start", { method: "POST" });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCameraBusy(false);
    }
  }

  async function emergency() {
    const message = state.emergency
      ? "Reset emergency mode and resume detection?"
      : "Emergency stop will turn every relay off and suspend detection. Continue?";
    if (!confirm(message)) return;
    setError("");
    setEmergencyBusy(true);
    try {
      const response = await request<{ success: boolean }>(
        state.emergency ? "/api/system/reset" : "/api/system/emergency-stop",
        { method: "POST" },
      );
      if (!response.success) setError("Controller did not confirm every relay. Verify the outputs.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setEmergencyBusy(false);
    }
  }

  const hasTiming = state.edge.connected && Number.isFinite(state.edge.round_trip_ms) && state.edge.round_trip_ms > 0;
  const roundTripSlaMet = hasTiming && state.edge.round_trip_ms <= 200;
  const hasWifi = state.edge.connected && Number.isFinite(state.edge.wifi_rssi) && state.edge.wifi_rssi !== 0;

  const systemPriority = state.emergency
    ? { tier: "Tier 1: Emergency Stop", desc: "NVS Latched · Circuits Isolated", tone: "danger" as const }
    : !state.esp32.connected
      ? { tier: "Tier 2: Link offline", desc: "Link Lost · Automatic Relays De-energized", tone: "danger" as const }
      : state.mode === "manual"
        ? { tier: "Manual control", desc: "Automatic switching paused", tone: "warn" as const }
        : state.relays.some(r => r.manual_override)
          ? { tier: "Tier 3: Manual Override", desc: "Dashboard Temporary Toggles Active", tone: "warn" as const }
          : { tier: "Tier 4: Automatic Occupancy", desc: "ESP-DL auto debounce", tone: "good" as const };

  return (
    <div className="page dashboard-page">
      <header className="topbar">
        <div className="topbar-title-group">
          <p className="eyebrow">Room control · Edge command</p>
          <h1>Energy command center</h1>
        </div>
        <div className="top-actions">
          <StatusPill tone={systemPriority.tone}>{systemPriority.tier}</StatusPill>
          <StatusPill tone={state.edge.connected ? "good" : "danger"}>
            {state.edge.connected ? "ESP-DL online" : "Edge offline"}
          </StatusPill>
          <button
            type="button"
            className={`emergency ${state.emergency ? "active" : ""}`}
            disabled={emergencyBusy || (state.emergency && !connected)}
            aria-busy={emergencyBusy}
            aria-pressed={state.emergency}
            onClick={emergency}
          >
            <TriangleAlert size={16} />
            {state.emergency ? "Reset system" : "Emergency stop"}
          </button>
        </div>
      </header>

      {error && <p className="inline-error" role="alert">{error}</p>}

      {state.emergency ? (
        <aside className="safety-alert-banner tier-1" role="alert">
          <div className="safety-banner-icon"><TriangleAlert size={20} /></div>
          <div className="safety-banner-content">
            <strong>Emergency stop active</strong>
            <p>
              Detection and manual control are suspended. Verify physical outputs if the controller has not
              confirmed the stop.
            </p>
          </div>
          <button
            type="button"
            className="button dark"
            disabled={emergencyBusy || (state.emergency && !connected)}
            onClick={emergency}
          >
            Reset System
          </button>
        </aside>
      ) : !state.esp32.connected ? (
        <aside className="safety-alert-banner tier-2" role="alert">
          <div className="safety-banner-icon"><ShieldAlert size={20} /></div>
          <div className="safety-banner-content">
            <strong>Controller status unavailable</strong>
            <p>Telemetry is unavailable. Displayed relay states are the last received values.</p>
          </div>
        </aside>
      ) : null}

      <div className="dashboard-stack">
        {/* Row 1: 3-column headline KPI bento row */}
        <section className="metrics-grid kpi-row-3" aria-label="Headline performance metrics">
          <MetricCard
            label="Round trip latency"
            value={hasTiming ? `${state.edge.round_trip_ms.toFixed(0)} ms` : "Unavailable"}
            detail={hasTiming ? "Latest frame against a 200 ms target" : "Awaiting edge frame"}
            icon={<Timer />}
            tone={!hasTiming ? "neutral" : roundTripSlaMet ? "good" : "danger"}
            badge={
              hasTiming ? (
                <StatusPill tone={roundTripSlaMet ? "good" : "danger"}>
                  {roundTripSlaMet ? "Within target" : "High latency"}
                </StatusPill>
              ) : (
                <StatusPill tone="neutral">Idle</StatusPill>
              )
            }
          />
          <MetricCard
            label="Energy avoided"
            value={`${energy?.energy_saved_kwh.toFixed(3) ?? "0.000"} kWh`}
            detail="Adaptive reduction vs all-on baseline"
            icon={<Leaf />}
            tone="good"
            badge={<StatusPill tone="good">Saved</StatusPill>}
          />
          <MetricCard
            label="Cost avoided"
            value={`₹${energy?.cost_saved.toFixed(2) ?? "0.00"}`}
            detail="Current reporting period"
            icon={<IndianRupee />}
            tone="info"
            badge={<StatusPill tone="info">Tariff</StatusPill>}
          />
        </section>

        {/* Row 2: 2:1 asymmetric hero split (Camera feed + Dark charcoal load anchor) */}
        <section className="hero-grid" aria-label="Live room camera and adaptive load">
          <article className="camera-panel panel">
            <div className="panel-heading">
              <div className="panel-heading-left">
                <span className={`live-dot ${state.camera.connected ? "" : "offline"}`} aria-hidden="true" />
                <div className="panel-heading-text">
                  <strong>Camera · Main room</strong>
                  <small>
                    {state.camera.connected
                      ? "Temporal tracking · sparse ESP-DL correction"
                      : "Waiting for physical camera"}
                  </small>
                </div>
              </div>
              <div className="camera-badges">
                <span><Gauge size={13} />{state.camera.fps.toFixed(1)} FPS</span>
                <span><Users size={13} />{state.detection.people_count} people</span>
              </div>
            </div>
            <div className="feed-wrap">
              {state.camera.connected ? (
                <img
                  src={`${apiBase}/api/camera/stream`}
                  alt="Live room camera with detection and zone overlays"
                />
              ) : (
                <div className="hardware-offline">
                  <CameraOff />
                  <strong>{connected && !state.camera.running ? "Camera stopped" : "Camera unavailable"}</strong>
                  <span>
                    {state.camera.error ??
                      (state.camera.running
                        ? "Waiting for a camera frame."
                        : "Start the camera to see the live feed.")}
                  </span>
                </div>
              )}
              <button
                type="button"
                className={`button camera-toggle ${state.camera.running ? "running" : ""}`}
                onClick={toggleCamera}
                aria-busy={cameraBusy}
                disabled={!connected || cameraBusy}
              >
                {state.camera.running ? "Stop camera" : "Start camera"}
              </button>
              <div className="feed-status">
                <Camera size={13} />
                {state.camera.health}
              </div>
            </div>
          </article>

          <aside className="live-summary" aria-label="Adaptive grid load summary">
            <div className="live-summary-head">
              <div>
                <p className="live-summary-label">
                  {state.esp32.connected ? "Adaptive grid load · Estimated draw" : "Adaptive grid load · Last reported draw"}
                </p>
                <strong className="live-summary-value">
                  {currentWatts.toFixed(0)}
                  <small>W</small>
                </strong>
              </div>
              <div className="live-summary-badge-tile" aria-hidden="true">
                <Zap size={24} strokeWidth={2} />
              </div>
            </div>

            <div className="load-meter-wrap">
              <div className="load-meter-meta">
                <span>Utilization</span>
                <span>{capacity > 0 ? `${loadPct}% of ${capacity}W` : "0%"}</span>
              </div>
              <div className="load-meter" aria-hidden="true">
                <i style={{ width: `${loadPct}%` }} />
              </div>
            </div>

            <div className="hero-nested-box">
              <dl>
                <div>
                  <dt>Occupied zones</dt>
                  <dd>{state.zones.filter(zone => zone.occupied).length} / {state.zones.length}</dd>
                </div>
                <div>
                  <dt>Relays active</dt>
                  <dd>{state.relays.filter(relay => relay.state === "on").length} / {state.relays.length}</dd>
                </div>
                <div>
                  <dt>Edge inference</dt>
                  <dd>{state.edge.inference_ms.toFixed(0)} ms</dd>
                </div>
                <div>
                  <dt>Round trip SLA</dt>
                  <dd className={roundTripSlaMet ? "good-color" : hasTiming ? "danger-color" : ""}>
                    {hasTiming ? `${state.edge.round_trip_ms.toFixed(0)} ms` : "Unavailable"}
                  </dd>
                </div>
                <div>
                  <dt>State priority</dt>
                  <dd
                    className={
                      systemPriority.tone === "good"
                        ? "good-color"
                        : systemPriority.tone === "warn"
                          ? "warn-color"
                          : "danger-color"
                    }
                  >
                    {systemPriority.tier.split(":")[0]}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="live-summary-foot">
              <span className="live-summary-label">{systemPriority.desc}</span>
              <StatusPill tone={connected ? "good" : "danger"}>
                {connected ? "Telemetry live" : "Reconnecting"}
              </StatusPill>
            </div>
          </aside>
        </section>

        {/* Row 3: Zone Activity & Relay Circuits */}
        <section className="section-heading">
          <div>
            <p className="eyebrow">Occupancy grid · 4-tier priority dispatch</p>
            <h2>Zone activity & relay circuits</h2>
          </div>
          <div className="section-meta-tags">
            <span className="sla-tag"><Timer size={12} /> SLA: p95 ≤ 200 ms</span>
            <span className="timing-tag"><ShieldCheck size={12} /> ESP32 Monotonic Timing Guards</span>
          </div>
        </section>

        <section className="zone-grid" aria-label="Zone relay circuits">
          {state.zones.length
            ? state.zones.map(zone => <ZoneCard key={zone.id} zone={zone} state={state} />)
            : connected
              ? <p className="zone-empty-note">No zones configured. Add one in Zone Studio.</p>
              : [1, 2, 3].map(id => <div className="zone-card skeleton" key={id} aria-hidden="true" />)}
        </section>

        {/* Row 4: Edge Diagnostics Strip */}
        <section className="metrics-grid" aria-label="Edge device diagnostics">
          <MetricCard
            label="Edge detector"
            value={`${state.edge.inference_fps.toFixed(1)} FPS`}
            detail={
              state.edge.connected
                ? `${state.edge.inference_ms.toFixed(0)} ms on ESP32-S3 (ESP-DL INT8)`
                : "Physical edge offline"
            }
            icon={<Cpu />}
            tone={state.edge.connected ? "good" : "danger"}
            badge={
              <StatusPill tone={state.edge.connected ? "good" : "danger"}>
                {state.edge.connected ? "ESP-DL" : "Offline"}
              </StatusPill>
            }
          />
          <MetricCard
            label="Edge frames"
            value={state.edge.connected ? String(state.edge.completed_frames) : "Offline"}
            detail={`${state.edge.timed_out_frames} timed out`}
            icon={<Gauge />}
          />
          <MetricCard
            label="Wi-Fi link & health"
            value={hasWifi ? `${state.edge.wifi_rssi} dBm` : "Unavailable"}
            detail={`${state.edge.dropped_keyframes} drops · ${state.edge.late_results} late · ${state.edge.protocol_errors} err`}
            icon={<Wifi />}
            tone={!hasWifi ? "neutral" : state.edge.wifi_rssi > -75 ? "good" : "warn"}
          />
          <MetricCard
            label="Relay activations"
            value={`${energy?.relay_activations ?? 0}`}
            detail="Acknowledged state transitions"
            icon={<Radio />}
          />
        </section>
      </div>
    </div>
  );
}
