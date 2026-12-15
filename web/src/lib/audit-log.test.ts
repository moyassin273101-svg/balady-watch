import { describe, expect, it } from "vitest";

import { dayStart, distinctValues, fieldChanges, isFiltered, matchesAudit, NO_FILTERS, pastFrom, type AuditFilters } from "./audit-log";
import type { AuditEntryOut } from "@/types";

const entry = (id: number, at: string, change: Partial<AuditEntryOut> = {}): AuditEntryOut => ({
  id, at, actor: "admin@deraah.test", action: "asset.create", entity: "asset", entity_id: String(id),
  before: null, after: null, outcome: "success", request_id: `req-${id}`, ...change,
});
const filter = (change: Partial<AuditFilters>): AuditFilters => ({ ...NO_FILTERS, ...change });

describe("filters over the loaded entries", () => {
  const row = entry(7, "2026-12-14T21:30:00Z", { actor: "Sara@deraah.test", action: "user_role.grant", outcome: "denied", entity_id: "ABC-77" });

  it("no filter keeps everything", () => {
    expect(isFiltered(NO_FILTERS)).toBe(false);
    expect(matchesAudit(row, NO_FILTERS)).toBe(true);
  });

  it("user, action and result match exactly", () => {
    expect(matchesAudit(row, filter({ actor: "Sara@deraah.test" }))).toBe(true);
    expect(matchesAudit(row, filter({ actor: "admin@deraah.test" }))).toBe(false);
    expect(matchesAudit(row, filter({ action: "user_role.grant", outcome: "denied" }))).toBe(true);
    expect(matchesAudit(row, filter({ outcome: "success" }))).toBe(false);
  });

  it("search ignores case and looks at user, action, entity, id and request id", () => {
    for (const q of ["sara", "ROLE", "asset", "abc-77", "req-7"]) expect(matchesAudit(row, filter({ q }))).toBe(true);
    expect(matchesAudit(row, filter({ q: "nobody" }))).toBe(false);
    expect(matchesAudit(row, filter({ q: "   " }))).toBe(true);
  });

  it("dates are Riyadh days, both ends included", () => {
    // 21:30 UTC on the 14th is 00:30 on the 15th in Riyadh.
    expect(matchesAudit(row, filter({ from: "2026-12-15" }))).toBe(true);
    expect(matchesAudit(row, filter({ to: "2026-12-14" }))).toBe(false);
    expect(matchesAudit(row, filter({ from: "2026-12-15", to: "2026-12-15" }))).toBe(true);
    expect(matchesAudit(row, filter({ from: "2026-12-16" }))).toBe(false);
    expect(dayStart("2026-12-15")).toBe(Date.UTC(2026, 11, 14, 21));
    expect([dayStart(""), dayStart("2026-02-30"), dayStart("15/12/2026")]).toEqual([null, null, null]);
  });

  it("choices are the distinct loaded values, sorted", () => {
    const rows = [entry(1, "2026-12-15T08:00:00Z", { actor: "b@x.test" }), entry(2, "2026-12-15T07:00:00Z", { actor: "a@x.test" }), entry(3, "2026-12-15T06:00:00Z", { actor: "b@x.test" })];
    expect(distinctValues(rows, "actor")).toEqual(["a@x.test", "b@x.test"]);
    expect(distinctValues(rows, "action")).toEqual(["asset.create"]);
  });

  it("older pages are not needed once the oldest loaded entry is before `from`", () => {
    const rows = [entry(2, "2026-12-15T08:00:00Z"), entry(1, "2026-12-13T08:00:00Z")];
    expect(pastFrom(rows, "2026-12-14")).toBe(true);
    expect(pastFrom(rows, "2026-12-12")).toBe(false);
    expect(pastFrom(rows, "")).toBe(false);
    expect(pastFrom([], "2026-12-14")).toBe(false);
  });
});

describe("what a row changed", () => {
  it("lists changed, added and removed fields, in key order, as text", () => {
    const changes = fieldChanges({ before: { status: "active", note: "x", same: 1 }, after: { status: "suspended", same: 1, robot: { id: 4 } } });
    expect(changes).toEqual([
      { key: "note", before: "x", after: "" },
      { key: "robot", before: "", after: '{"id":4}' },
      { key: "status", before: "active", after: "suspended" },
    ]);
  });

  it("a row with only `after` lists every field; none lists nothing", () => {
    expect(fieldChanges({ before: null, after: { count: 3 } })).toEqual([{ key: "count", before: "", after: "3" }]);
    expect(fieldChanges({ before: null, after: null })).toEqual([]);
    expect(fieldChanges({ before: { id: null }, after: { id: 67 } })).toEqual([{ key: "id", before: "", after: "67" }]);
  });
});
