import type { ReactNode } from "react";

/** Literal class names shared by the forms (Tailwind must see them). */
export const INPUT = "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand";
const BUTTON = "inline-flex items-center justify-center gap-2 rounded-[10px] px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-60";
/** Primary: brand with white SemiBold text, brand-dark on hover. Secondary: white with a line border. */
export const BTN_PRIMARY = `${BUTTON} bg-brand text-white hover:bg-brand-dark`;
export const BTN_SECONDARY = `${BUTTON} border border-line bg-surface text-ink hover:bg-canvas`;
export const BTN_DANGER = `${BUTTON} bg-danger text-white hover:bg-danger-ink`;

/**
 * A labelled field with its validation message under it. `errorId` names the message, so a
 * control outside this field can point at it with aria-describedby.
 */
export function Field({ label, error, errorId, hint, children }: {
  label: string;
  error?: string | null;
  errorId?: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
      {error && (
        <span id={errorId} role="alert" className="mt-1 block text-xs text-danger-ink">
          {error}
        </span>
      )}
    </label>
  );
}

/** A message box: `danger` for a failure, `warning` for something to read before going on. */
export function Notice({ tone, children }: { tone: "danger" | "warning" | "ok" | "info"; children: ReactNode }) {
  const classes = {
    danger: "bg-danger-soft text-danger-ink",
    warning: "bg-warning-soft text-warning-ink",
    ok: "bg-ok-soft text-ok-ink",
    info: "bg-brand-soft text-ink",
  }[tone];
  return (
    <div role={tone === "danger" ? "alert" : "note"} className={`rounded-lg px-3 py-2 text-sm ${classes}`}>
      {children}
    </div>
  );
}
