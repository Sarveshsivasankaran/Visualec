import { useState } from "react";
import { CheckCircle2, CircleAlert, Clock, TriangleAlert } from "lucide-react";
import StatusPill from "../components/StatusPill";
import { LiveEvent } from "../types";

const failureStates = new Set(["critical", "error", "failed", "offline"]);
const warningStates = new Set(["warning", "warn", "timeout", "timed_out", "late", "degraded"]);

type LogFilter = "all" | "alerts" | "ok";

function formatEventTime(timestamp: string): string {
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime()) ? "Unknown" : date.toLocaleTimeString();
}

export default function Logs({ events }: { events: LiveEvent[] }) {
  const [filter, setFilter] = useState<LogFilter>("all");
  const recent = events.slice(0, 15);
  const rows = recent.filter(event => {
    const status = String(event.status ?? "").toLowerCase();
    const isAlert = failureStates.has(status) || warningStates.has(status);
    if (filter === "alerts") return isAlert;
    if (filter === "ok") return !isAlert;
    return true;
  });

  const alertCount = recent.filter(event => {
    const status = String(event.status ?? "").toLowerCase();
    return failureStates.has(status) || warningStates.has(status);
  }).length;

  return (
    <div className="page">
      <header className="topbar">
        <div className="topbar-title-group">
          <p className="eyebrow">Audit · Live telemetry</p>
          <h1>System event log</h1>
        </div>
        <div className="log-toolbar">
          {recent.length > 0 ? (
            <div className="log-filter-tabs" role="tablist" aria-label="Filter events">
              <button
                type="button"
                role="tab"
                aria-selected={filter === "all"}
                className={filter === "all" ? "active" : ""}
                onClick={() => setFilter("all")}
              >
                All ({recent.length})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={filter === "alerts"}
                className={filter === "alerts" ? "active" : ""}
                onClick={() => setFilter("alerts")}
              >
                Alerts ({alertCount})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={filter === "ok"}
                className={filter === "ok" ? "active" : ""}
                onClick={() => setFilter("ok")}
              >
                OK ({recent.length - alertCount})
              </button>
            </div>
          ) : null}
          <StatusPill tone={alertCount > 0 ? "warn" : "good"}>Live · {recent.length}/15</StatusPill>
        </div>
      </header>

      <section className="panel logs-panel" role="table" aria-label="Recent system events">
        <div className="log-header logs-table-head" role="row">
          <span role="columnheader">Event</span>
          <span role="columnheader">Source</span>
          <span role="columnheader">Status</span>
          <span role="columnheader" className="log-header-right">Time</span>
        </div>

        {rows.length ? (
          rows.map(event => {
            const status = String(event.status ?? "").toLowerCase();
            const failed = failureStates.has(status);
            const warned = !failed && warningStates.has(status);
            const tone = failed ? "danger" : warned ? "warn" : "good";
            const iconClass = failed ? "failed" : warned ? "warn" : "";
            return (
              <div className="log-row" role="row" key={event.id}>
                <div className="log-event-cell" role="cell">
                  <span className={`log-event-icon ${iconClass}`} aria-hidden="true">
                    {failed ? <CircleAlert size={16} /> : warned ? <TriangleAlert size={15} /> : <CheckCircle2 size={16} />}
                  </span>
                  <div className="log-event-text">
                    <strong>{event.message}</strong>
                    <small>{event.type}</small>
                  </div>
                </div>
                <span className="log-source" role="cell">{event.source}</span>
                <div role="cell">
                  <StatusPill tone={tone}>{event.status}</StatusPill>
                </div>
                <time className="log-time" role="cell">
                  <Clock size={13} />
                  {formatEventTime(event.timestamp)}
                </time>
              </div>
            );
          })
        ) : recent.length ? (
          <div className="empty-state" role="status">
            No {filter === "alerts" ? "alert" : "normal"} events in the latest 15 entries.
          </div>
        ) : (
          <div className="empty-state" role="status">
            Waiting for live camera, detection, occupancy, relay, and system events.
          </div>
        )}
      </section>
    </div>
  );
}
