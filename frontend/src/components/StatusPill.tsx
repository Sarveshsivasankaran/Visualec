import { ReactNode } from "react";

export default function StatusPill({
  tone = "neutral",
  children,
}: {
  tone?: "good" | "info" | "warn" | "danger" | "dark" | "neutral";
  children: ReactNode;
}) {
  return (
    <span className={`status-pill ${tone}`}>
      <span className="status-dot" aria-hidden="true" />
      {children}
    </span>
  );
}
