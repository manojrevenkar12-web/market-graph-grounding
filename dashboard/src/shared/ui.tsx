import type { ReactNode } from "react";
import "./ui.css";

export function Skeleton({ rows = 4, label }: { rows?: number; label: string }) {
  return (
    <div className="skeleton" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton-row" style={{ width: `${92 - i * 9}%` }} />)}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <p className="state-title">The results could not be loaded.</p>
      <p className="state-body">{message}. Run <code>mgg export</code> to write <code>public/data</code>, then try again.</p>
      <button className="button" onClick={onRetry}>Try again</button>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="state">
      <p className="state-title">{title}</p>
      <p className="state-body">{children}</p>
    </div>
  );
}

export function Flag({ on, children }: { on: boolean; children: ReactNode }) {
  return <span className={`flag ${on ? "flag-on" : "flag-off"}`}>{children}</span>;
}

export function Segmented<T extends string>({ value, options, onChange, label }:
  { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} role="radio" aria-checked={value === o.value} className={value === o.value ? "seg seg-on" : "seg"}
          onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}
