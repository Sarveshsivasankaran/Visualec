import { useState } from "react";
import { Activity, Camera, CameraOff, Clock3, Cpu, Gauge, Leaf, Power, Radio, ShieldAlert, ShieldCheck, Timer, TriangleAlert, Users, Wifi, Zap } from "lucide-react";
import { apiBase, request } from "../api";
import MetricCard from "../components/MetricCard";
import StatusPill from "../components/StatusPill";
import { Relay, SystemState, ZoneState } from "../types";

function formatDuration(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes}m ${Math.floor(seconds % 60)}s` : `${Math.floor(seconds)}s`;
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
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  // 4-Tier State Priority Resolution:
  // Tier 1 (Highest): Emergency Stop - Latched into NVS, forces all relays OFF
  // Tier 2: Offline - Loss of link / Stale input safety timeout
  // Tier 3: Manual Override - Temporary dashboard toggle
  // Tier 4: Automatic Occupancy - ESP-DL bounding box & debounce
  let tierLabel = "Tier 4: Standby";
  let tierTone: "good" | "warn" | "danger" | "neutral" = "neutral";
  let stateDescription = "Standby · automatic debounce active";

  if (state.emergency) {
    tierLabel = "Tier 1: E-Stop";
    tierTone = "danger";
    stateDescription = "Emergency stop requested";
  } else if (!state.esp32.connected) {
    tierLabel = "Tier 2: Offline";
    tierTone = "danger";
    stateDescription = "Controller offline · Last known state";
  } else if (relay.manual_override) {
    tierLabel = `Tier 3: Override (${Math.ceil(relay.manual_override_remaining_seconds ?? 0)}s)`;
    tierTone = "warn";
    stateDescription = `Manual override · Auto-revert in ${Math.ceil(relay.manual_override_remaining_seconds ?? 0)}s`;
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
      {error && <p role="alert">{error}</p>}
      <div className="appliance-row">
        <div className="appliance-meta">
          <span className={`power-icon ${isRelayOn ? "on" : ""} ${state.emergency ? "danger" : ""}`}>
            <Power size={17} />
          </span>
          <div className="appliance-info">
            <div className="appliance-title">
              <strong>{relay.name}</strong>
              {relay.rated_wattage ? <span className="wattage-tag">{relay.rated_wattage}W</span> : null}
            </div>
            <span className={`priority-tier-badge tone-${tierTone}`}>{tierLabel}</span>
            <small>{stateDescription}</small>
          </div>
        </div>

        <div className="segmented">
          <button
            disabled={controlsDisabled}
            className={isRelayOn ? "selected" : ""}
            aria-label={`Turn ${relay.name} on`}
            onClick={() => setRelay(true)}
            title={state.emergency ? "Locked by Emergency Stop" : !state.esp32.connected ? "Locked: Controller offline" : "Force Relay ON"}
          >
            On
          </button>
          <button
            disabled={controlsDisabled}
            className={relay.state === "off" ? "selected" : ""}
            aria-label={`Turn ${relay.name} off`}
            onClick={() => setRelay(false)}
            title={state.emergency ? "Locked by Emergency Stop" : !state.esp32.connected ? "Locked: Controller offline" : "Force Relay OFF"}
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
  return (
    <article className={`zone-card ${zone.occupied ? "occupied" : ""} ${state.emergency ? "emergency-locked" : ""}`}>
      <div className="zone-head">
        <span className="zone-swatch" style={{ background: zone.colour }} />
        <div>
          <p>{zone.name}</p>
          <strong>{zone.occupied ? "Occupied" : zone.raw_occupied ? "Confirming…" : "Vacant"}</strong>
        </div>
        <div className="zone-head-badges">
          <span className="people-count" title={`${zone.people_count} person(s) detected`}>
            <Users size={14} />{zone.people_count}
          </span>
        </div>
      </div>

      <div className="zone-stats">
        <span><Clock3 size={14} /> {formatDuration(zone.occupancy_duration_seconds)}</span>
        <span><Radio size={14} /> {relays.length === 1 ? "1 relay" : relays.length + " relays"}</span>
        {watts > 0 && <span><Zap size={14} /> {watts}W rated</span>}
      </div>
      {relays.length ? relays.map(relay => (
        <RelayControl key={relay.id} relay={relay} zone={zone} state={state} />
      )) : <p>No relay assigned. Choose one in Zone Studio.</p>}
    </article>
  );
}

export default function Dashboard({ state: telemetry, connected }: { state: SystemState; connected: boolean }) {
  const [cameraBusy, setCameraBusy] = useState(false);
  const [emergencyBusy, setEmergencyBusy] = useState(false);
  const [error, setError] = useState("");
  const state: SystemState = connected ? telemetry : {
    ...telemetry,
    esp32: { connected: false },
    edge: { ...telemetry.edge, connected: false },
    camera: { ...telemetry.camera, connected: false, error: "Waiting for live telemetry" },
  };
  const energy = state.energy;
  const capacity = state.relays.reduce((sum, relay) => sum + relay.rated_wattage, 0);

  async function toggleCamera() {
    if (!connected || cameraBusy) return;
    setCameraBusy(true);
    setError("");
    try {
      await request(state.camera.running ? "/api/camera/stop" : "/api/camera/start", { method: "POST" });
    } catch (err) {
      setError(String(err));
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
      const response = await request<{ success: boolean }>(state.emergency ? "/api/system/reset" : "/api/system/emergency-stop", { method: "POST" });
      if (!response.success) setError("Controller did not confirm every relay. Verify the outputs.");
    } catch (err) {
      setError(String(err));
    } finally {
      setEmergencyBusy(false);
    }
  }

  const hasTiming = state.edge.connected && state.edge.round_trip_ms > 0;
  const roundTripSlaMet = hasTiming && state.edge.round_trip_ms <= 200;

  // Active priority status across system
  const systemPriority = state.emergency
    ? { tier: "Tier 1: Emergency Stop", desc: "NVS Latched · Circuits Isolated", tone: "danger" as const }
    : !state.esp32.connected
    ? { tier: "Tier 2: Link offline", desc: "Link Lost · Automatic Relays De-energized", tone: "danger" as const }
    : state.mode === "manual"
    ? { tier: "Manual control", tone: "warn" as const }
    : state.relays.some(r => r.manual_override)
    ? { tier: "Tier 3: Manual Override", desc: "Dashboard Temporary Toggles Active", tone: "warn" as const }
    : { tier: "Tier 4: Automatic Occupancy", desc: "ESP-DL On-Device Bounding Box & Debounce", tone: "good" as const };

  return (
    <div className="page dashboard-page">
      <header className="topbar">
        <div>
          <p className="eyebrow">ROOM CONTROL / EDGE COMMAND</p>
          <h1>Energy command center</h1>
        </div>
        <div className="top-actions">
          <StatusPill tone={systemPriority.tone}>{systemPriority.tier}</StatusPill>
          <StatusPill tone={state.edge.connected ? "good" : "danger"}>
            {state.edge.connected ? "ESP-DL online" : "Edge offline"}
          </StatusPill>
          <button
            className={`emergency ${state.emergency ? "active" : ""}`}
            disabled={emergencyBusy || (state.emergency && !connected)}
            onClick={emergency}
          >
            <TriangleAlert size={18} />
            {state.emergency ? "Reset system" : "Emergency stop"}
          </button>
        </div>
      </header>

      {error && <p role="alert">{error}</p>}
      {state.emergency ? (
        <aside className="safety-alert-banner tier-1" role="alert">
          <div className="safety-banner-icon"><TriangleAlert size={20} /></div>
          <div className="safety-banner-content">
            <strong>Emergency stop active</strong>
            <p>Detection and manual control are suspended. Verify physical outputs if the controller has not confirmed the stop.</p>
          </div>
          <button className="button primary" disabled={emergencyBusy || (state.emergency && !connected)} onClick={emergency}>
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

      <section className="hero-grid">
        <article className="camera-panel panel">
          <div className="panel-heading">
            <div>
              <span className={`live-dot ${state.camera.connected ? "" : "offline"}`} />
              <div>
                <strong>Camera · Main room</strong>
                <small>{state.camera.connected ? "Temporal tracking · sparse ESP-DL correction" : "Waiting for physical camera"}</small>
              </div>
            </div>
            <div className="camera-badges">
              <span><Gauge size={14} />{state.camera.fps.toFixed(1)} FPS</span>
              <span><Users size={14} />{state.detection.people_count} people</span>
            </div>
          </div>
          <div className="feed-wrap">
            {state.camera.connected ? (
              <img src={`${apiBase}/api/camera/stream`} alt="Live room camera with detection and zone overlays" />
            ) : (
              <div className="hardware-offline">
                <CameraOff />
                <strong>{connected && !state.camera.running ? "Camera stopped" : "Camera unavailable"}</strong>
                <span>{state.camera.error ?? (state.camera.running ? "Waiting for a camera frame." : "Start the camera to see the live feed.")}</span>
              </div>
            )}
            <button type="button" className="button camera-toggle" onClick={toggleCamera}
              disabled={!connected || cameraBusy}>
              {state.camera.running ? "Stop camera" : "Start camera"}
            </button>
            <div className="feed-status"><Camera size={14} />{state.camera.health}</div>
          </div>
        </article>

        <aside className="live-summary panel">
          <div className="pulse-orb"><Zap size={28} /><span /></div>
          <p>Adaptive grid load</p>
          <strong>{energy?.current_power_watts.toFixed(0) ?? "0"}<small> W</small></strong>
          <span>{state.esp32.connected ? "Estimated draw" : "Last reported draw"}</span>
          <div className="load-meter"><i style={{ width: `${capacity ? Math.min(100, (energy?.current_power_watts || 0) * 100 / capacity) : 0}%` }} /></div>
          <dl>
            <div><dt>Occupied zones</dt><dd>{state.zones.filter(zone => zone.occupied).length} / {state.zones.length}</dd></div>
            <div><dt>Relays active</dt><dd>{state.relays.filter(relay => relay.state === "on").length} / {state.relays.length}</dd></div>
            <div><dt>Edge inference</dt><dd>{state.edge.inference_ms.toFixed(0)} ms</dd></div>
            <div><dt>Round trip SLA</dt><dd className={roundTripSlaMet ? "good-color" : "danger-color"}>{hasTiming ? state.edge.round_trip_ms.toFixed(0) + " ms" : "Unavailable"}</dd></div>
            <div><dt>State priority</dt><dd className={systemPriority.tone === "good" ? "good-color" : systemPriority.tone === "warn" ? "" : "danger-color"}>{systemPriority.tier.split(":")[0]}</dd></div>
          </dl>
          <StatusPill tone={connected ? "good" : "danger"}>{connected ? "Telemetry live" : "Reconnecting"}</StatusPill>
        </aside>
      </section>

      <section className="section-heading">
        <div>
          <p className="eyebrow">OCCUPANCY GRID · 4-TIER PRIORITY DISPATCH</p>
          <h2>Zone activity & relay circuits</h2>
        </div>
        <div className="section-meta-tags">
          <span className="sla-tag"><Timer size={12} /> SLA: p95 ≤ 200 ms</span>
          <span className="timing-tag"><ShieldCheck size={12} /> ESP32 Monotonic Timing Guards</span>
        </div>
      </section>

      <section className="zone-grid">
        {state.zones.length
          ? state.zones.map(zone => <ZoneCard key={zone.id} zone={zone} state={state} />)
          : connected ? <p>No zones configured. Add one in Zone Studio.</p> : [1, 2, 3].map(id => <div className="zone-card skeleton" key={id} />)}
      </section>

      <section className="metrics-grid">
        <MetricCard
          label="Round trip latency"
          value={hasTiming ? state.edge.round_trip_ms.toFixed(0) + " ms" : "Unavailable"}
          detail={hasTiming ? "Latest frame against a 200 ms target" : "Awaiting edge frame"}
          icon={<Timer />}
          tone={!hasTiming ? "neutral" : roundTripSlaMet ? "good" : "warn"}
          badge={hasTiming && (
            <StatusPill tone={roundTripSlaMet ? "good" : "danger"}>
              {roundTripSlaMet ? "Within target" : "High latency"}
            </StatusPill>
          )}
        />
        <MetricCard
          label="Edge detector"
          value={`${state.edge.inference_fps.toFixed(1)} FPS`}
          detail={state.edge.connected ? `${state.edge.inference_ms.toFixed(0)} ms on ESP32-S3 (ESP-DL INT8)` : "Physical edge offline"}
          icon={<Cpu />}
          tone={state.edge.connected ? "good" : "danger"}
          badge={<StatusPill tone={state.edge.connected ? "good" : "danger"}>{state.edge.connected ? "ESP-DL" : "Offline"}</StatusPill>}
        />
        <MetricCard
          label="Edge frames"
          value={state.edge.connected ? String(state.edge.completed_frames) : "Offline"}
          detail={state.edge.timed_out_frames + " timed out"}
          icon={<Gauge />}
        />
        <MetricCard
          label="Wi-Fi link & health"
          value={state.edge.connected && state.edge.wifi_rssi ? state.edge.wifi_rssi + " dBm" : "Unavailable"}
          detail={`${state.edge.dropped_keyframes} drops · ${state.edge.late_results} late · ${state.edge.protocol_errors} err`}
          icon={<Wifi />}
          tone={!state.edge.connected ? "neutral" : (state.edge.wifi_rssi || -100) > -75 ? "good" : "warn"}
        />
      </section>

      <section className="metrics-grid">
        <MetricCard
          label={state.esp32.connected ? "Estimated draw" : "Last reported draw"}
          value={`${energy?.current_power_watts.toFixed(0) ?? 0} W`}
          detail="Across active relay loads"
          icon={<Activity />}
        />
        <MetricCard
          label="Energy avoided"
          value={`${energy?.energy_saved_kwh.toFixed(3) ?? "0.000"} kWh`}
          detail="Adaptive reduction vs all-on baseline"
          icon={<Leaf />}
          tone="good"
        />
        <MetricCard
          label="Cost avoided"
          value={`₹${energy?.cost_saved.toFixed(2) ?? "0.00"}`}
          detail="Current reporting period"
          icon={<Zap />}
          tone="good"
        />
        <MetricCard
          label="Relay activations"
          value={`${energy?.relay_activations ?? 0}`}
          detail="Acknowledged state transitions"
          icon={<Radio />}
        />
      </section>
    </div>
  );
}

