"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { BranchStatusBadge } from "./branch-status-badge";
import { statusOf, type BranchRow } from "@/lib/branch-profile";

const COLUMNS = ["branch", "city", "municipality", "region", "status", "licenses", "attention"] as const;

/** The branches in scope: open ones first, those with licenses needing attention first; a closed branch has no counts («—»). */
export function BranchTable({ rows }: { rows: BranchRow[] }) {
  const t = useTranslate();
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-canvas text-muted">
          <tr>
            {COLUMNS.map((column) => (
              <th key={column} scope="col" className="px-3 py-2 text-start font-medium">{t(`branches.columns.${column}`)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className={`border-t border-line ${row.is_active ? "" : "text-muted"}`}>
              <td className="px-3 py-2">
                <Link href={`/branches/${row.id}`} className="font-semibold text-brand hover:underline">{row.name}</Link>
                <span className="block font-mono text-xs text-muted" dir="ltr">{row.code}</span>
              </td>
              <td className="px-3 py-2">{row.city ?? "—"}</td>
              <td className="px-3 py-2">{row.municipality ?? "—"}</td>
              <td className="px-3 py-2">{row.region?.name ?? "—"}</td>
              <td className="px-3 py-2"><BranchStatusBadge status={statusOf(row)} /></td>
              <td className="px-3 py-2">{row.licenses ?? "—"}</td>
              <td className="px-3 py-2">
                {row.attention === null ? (
                  <span className="text-muted">—</span>
                ) : row.attention > 0 ? (
                  <span className="inline-flex whitespace-nowrap rounded-full bg-danger px-2.5 py-0.5 text-xs font-semibold text-white">{row.attention}</span>
                ) : (
                  <span className="text-muted">0</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
