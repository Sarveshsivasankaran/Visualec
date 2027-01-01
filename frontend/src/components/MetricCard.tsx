import { ReactNode } from "react";

export default function MetricCard({
  label,
  value,
  detail,
  icon,
  tone,
  badge,
}: {
  label: string;
  value: string;
  detail: string;
  icon: ReactNode;
  tone?: "good" | "info" | "warn" | "danger" | "neutral";
  badge?: ReactNode;
}) {
  return (
    <article className={`metric-card ${tone ? `tone-${tone}` : ""}`}>
      <div className="metric-card-top">
        <div className="metric-card-label">
          <p>{label}</p>
        </div>
        <div className="metric-icon" aria-hidden="true">{icon}</div>
      </div>
      <div className="metric-card-bottom">
        <strong className="metric-value">{value}</strong>
        {badge ? <div className="metric-badge">{badge}</div> : null}
        <span className="metric-detail">{detail}</span>
      </div>
    </article>
  );
}
