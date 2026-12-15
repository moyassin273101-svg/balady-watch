"use client";

import { useTranslate } from "@refinedev/core";

import { CARD_ORDER, type CountsGroup } from "@/lib/license-dashboard";

import { BAND_STYLE } from "./band-style";

/** The band colours with their names. */
export function BandLegend() {
  const t = useTranslate();
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {CARD_ORDER.map((band) => (
        <li key={band} className="inline-flex items-center gap-1.5">
          <span className={`size-2.5 rounded-sm ${BAND_STYLE[band].bar}`} aria-hidden />
          {t(`licenseDashboard.bands.${band}`)}
        </li>
      ))}
    </ul>
  );
}

/** One horizontal bar split by band; the text label carries the numbers for screen readers. */
function Bar({ group }: { group: CountsGroup }) {
  const t = useTranslate();
  const text = CARD_ORDER.filter((band) => group.counts[band] > 0)
    .map((band) => `${t(`licenseDashboard.bands.${band}`)}: ${group.counts[band]}`)
    .join("، ");
  return (
    <div className="flex h-3 w-full overflow-hidden rounded-full bg-canvas" role="img" aria-label={text}>
      {CARD_ORDER.map((band) =>
        group.counts[band] > 0 ? (
          <span key={band} className={BAND_STYLE[band].bar} style={{ width: `${(group.counts[band] * 100) / Math.max(group.total, 1)}%` }} title={`${t(`licenseDashboard.bands.${band}`)}: ${group.counts[band]}`} />
        ) : null,
      )}
    </div>
  );
}

interface StackedBarsProps {
  groups: CountsGroup[];
  /** The group the page is filtered to, if any. */
  selected?: string | null;
  /** When set, each row is a button that filters the page. */
  onSelect?: (key: string) => void;
  /** Rows that may not be chosen (shown as plain rows). */
  fixed?: string;
}

/** A row per group: name, total, and its bar. */
export function StackedBars({ groups, selected = null, onSelect, fixed }: StackedBarsProps) {
  return (
    <ul className="space-y-3">
      {groups.map((group) => {
        const body = (
          <>
            <span className="flex items-center justify-between gap-2 text-sm">
              <span className="font-medium">{group.label}</span>
              <span className="text-xs text-muted tabular-nums">{group.total}</span>
            </span>
            <Bar group={group} />
          </>
        );
        const active = selected === group.key;
        return (
          <li key={group.key}>
            {onSelect && group.key !== fixed ? (
              <button
                type="button"
                aria-pressed={active}
                onClick={() => onSelect(group.key)}
                className={`block w-full space-y-1.5 rounded-lg p-2 text-start hover:bg-canvas ${active ? "bg-brand-soft" : ""}`}
              >
                {body}
              </button>
            ) : (
              <div className="space-y-1.5 p-2">{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
