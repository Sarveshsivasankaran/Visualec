import { lazy, Suspense, useState } from "react";
import {
  BarChart3,
  ChevronsUpDown,
  LayoutDashboard,
  Map,
  ScrollText,
  Settings as SettingsIcon,
} from "lucide-react";
import StatusPill from "./components/StatusPill";
import { useVisualecSocket } from "./hooks/useVisualecSocket";
import Dashboard from "./pages/Dashboard";

const ZoneEditor = lazy(() => import("./pages/ZoneEditor"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Logs = lazy(() => import("./pages/Logs"));
const Settings = lazy(() => import("./pages/Settings"));

const pages = [
  { id: "dashboard", label: "Overview", icon: LayoutDashboard },
  { id: "zones", label: "Zone studio", icon: Map },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "logs", label: "Event log", icon: ScrollText },
  { id: "settings", label: "Settings", icon: SettingsIcon },
] as const;

export default function App() {
  const [page, setPage] = useState<(typeof pages)[number]["id"]>("dashboard");
  const { state, connected } = useVisualecSocket();
  const deviceLabel = state.edge.device_id || "visualec-esp32-s3";
  const edgeOnline = connected && state.edge.connected;

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">Skip to content</a>

      <div className="mobile-brand-bar">
        <div className="mobile-brand-left">
          <img src="/visualec-logo.svg" alt="Visualec logo" width={28} height={28} />
          <strong>visualec</strong>
        </div>
        <StatusPill tone={connected ? "good" : "danger"}>
          {connected ? "Live" : "Offline"}
        </StatusPill>
      </div>

      <aside className="sidebar" aria-label="Workspace sidebar">
        <div className="brand">
          <img src="/visualec-logo.svg" alt="Visualec logo" width={34} height={34} />
          <div className="brand-wordmark">
            <strong>visualec</strong>
            <small>adaptive grid</small>
          </div>
        </div>

        <button
          type="button"
          className="workspace-card"
          onClick={() => setPage("settings")}
          title="Open hardware gateway settings"
        >
          <div className="workspace-card-info">
            <strong>{deviceLabel}</strong>
            <span>
              <span className={`status-dot ${edgeOnline ? "online" : ""}`} aria-hidden="true" />
              {edgeOnline ? "ESP32-S3 online" : connected ? "Edge offline" : "Edge workspace"}
            </span>
          </div>
          <ChevronsUpDown size={15} aria-hidden="true" />
        </button>

        <nav className="sidebar-nav" aria-label="Primary navigation">
          {pages.map(item => (
            <button
              key={item.id}
              type="button"
              className={page === item.id ? "active" : ""}
              aria-current={page === item.id ? "page" : undefined}
              onClick={() => setPage(item.id)}
            >
              <item.icon size={18} aria-hidden="true" />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-foot">
            <div className="sidebar-avatar" aria-hidden="true">
              VL
              <span className={`avatar-dot ${connected ? "online" : ""}`} />
            </div>
            <div className="sidebar-foot-text">
              <strong>{connected ? "Live telemetry" : "Reconnecting"}</strong>
              <span>{connected ? "WebSocket connected" : "Backend unavailable"}</span>
            </div>
          </div>
        </div>
      </aside>

      <main id="main-content" tabIndex={-1}>
        {page === "dashboard" && <Dashboard state={state} connected={connected} />}
        <Suspense fallback={<div className="page"><div className="empty-state">Loading workspace…</div></div>}>
          {page === "zones" ? (
            <ZoneEditor cameraConnected={connected && state.camera.connected} relays={state.relays} />
          ) : null}
          {page === "analytics" ? <Analytics energy={state.energy} /> : null}
          {page === "logs" ? <Logs events={state.events ?? []} /> : null}
          {page === "settings" ? <Settings state={state} /> : null}
        </Suspense>
      </main>
    </div>
  );
}
