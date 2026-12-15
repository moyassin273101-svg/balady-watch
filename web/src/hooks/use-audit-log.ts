"use client";

import { useState } from "react";

import { useLoad } from "@/hooks/use-load";
import { apiFetch } from "@/lib/api";
import { AUDIT_PAGE_SIZE } from "@/lib/audit-log";
import type { AuditEntryOut } from "@/types";

interface Page {
  rows: AuditEntryOut[];
  /** The cursor of the next (older) page; null when the oldest entry is loaded. */
  next: number | null;
}

async function fetchPage(cursor: number | null): Promise<Page> {
  const query = new URLSearchParams({ limit: String(AUDIT_PAGE_SIZE) });
  if (cursor !== null) query.set("cursor", String(cursor));
  const { data, nextCursor } = await apiFetch<AuditEntryOut[]>(`/admin/audit-log?${query.toString()}`);
  return { rows: data, next: nextCursor ?? null };
}

const NOTHING: Promise<Page> = Promise.resolve({ rows: [], next: null });

interface Older extends Page {
  /** The first page these older pages continue; stale once the first page is reloaded. */
  after: Page | null;
  busy: boolean;
  error: Error | null;
}

/** The activity log, newest first; `loadOlder` appends the next page by its cursor. */
export function useAuditLog(enabled: boolean) {
  const first = useLoad(() => (enabled ? fetchPage(null) : NOTHING), String(enabled));
  const [older, setOlder] = useState<Older>({ rows: [], next: null, after: null, busy: false, error: null });
  const head = first.data;
  const own = head !== null && older.after === head;
  const entries = head ? (own ? [...head.rows, ...older.rows] : head.rows) : [];
  const next = head ? (own && older.rows.length > 0 ? older.next : head.next) : null;

  const loadOlder = (): void => {
    if (!head || next === null || (own && older.busy)) return;
    const base: Older = own ? older : { rows: [], next: null, after: head, busy: false, error: null };
    setOlder({ ...base, busy: true, error: null });
    fetchPage(next).then(
      (page) => setOlder((s) => (s.after === head ? { ...s, rows: [...s.rows, ...page.rows], next: page.next, busy: false } : s)),
      (error: Error) => setOlder((s) => (s.after === head ? { ...s, busy: false, error } : s)),
    );
  };

  return {
    entries,
    next,
    loading: first.loading,
    loadingMore: own && older.busy,
    error: first.error ?? (own ? older.error : null),
    reload: first.reload,
    loadOlder,
  };
}
