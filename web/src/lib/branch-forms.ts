"use client";

import { apiFetch } from "./api";
import { zBranchCreate, zBranchPatch } from "@/schemas/generated/zod.gen";
import type { BranchCreate, BranchDetail, BranchPatch } from "@/types";

/**
 * The branch forms (create, edit, deactivate) over POST /branches and PATCH /branches/{id}.
 * The bodies are checked with the generated schemas before they are sent; the server decides
 * (permission, region scope, a taken code) and its Arabic message is shown as it is.
 */

export interface BranchForm {
  code: string;
  name: string;
  city: string;
  municipality: string;
  /** A region id, or "" for none. */
  region: string;
}

export const EMPTY_BRANCH_FORM: BranchForm = { code: "", name: "", city: "", municipality: "", region: "" };

/** The fields a form shows; `code` only when creating (a code never changes afterwards). */
export type BranchField = keyof BranchForm;

export function formOf(branch: BranchDetail): BranchForm {
  return {
    code: branch.code, name: branch.name, city: branch.city ?? "", municipality: branch.municipality ?? "",
    region: branch.region_id === null ? "" : String(branch.region_id),
  };
}

const JSON_HEADERS = { "Content-Type": "application/json" };

const optional = (value: string): string | null => (value.trim() === "" ? null : value.trim());
const regionOf = (value: string): number | null => (value === "" ? null : Number(value));

export type Checked<T> = { ok: true; body: T } | { ok: false; fields: BranchField[] };

function fieldsOf(issues: readonly { path: readonly PropertyKey[] }[]): BranchField[] {
  const names: Record<string, BranchField> = { code: "code", name: "name", city: "city", municipality: "municipality", region_id: "region" };
  return [...new Set(issues.map((issue) => names[String(issue.path[0])]).filter((field): field is BranchField => Boolean(field)))];
}

/** The POST /branches body: trimmed, empty optional fields as null. */
export function createBody(form: BranchForm): Checked<BranchCreate> {
  const parsed = zBranchCreate.safeParse({
    code: form.code.trim(), name: form.name.trim(), city: optional(form.city), municipality: optional(form.municipality), region_id: regionOf(form.region),
  });
  return parsed.success ? { ok: true, body: parsed.data } : { ok: false, fields: fieldsOf(parsed.error.issues) };
}

/** The PATCH body: only the fields that changed (a cleared region is sent as null); null when nothing changed. */
export function patchBody(before: BranchDetail, form: BranchForm): Checked<BranchPatch> | null {
  const after = { name: form.name.trim(), city: optional(form.city), municipality: optional(form.municipality), region_id: regionOf(form.region) };
  const changed: Record<string, unknown> = {};
  if (after.name !== before.name) changed.name = after.name;
  if (after.city !== before.city) changed.city = after.city;
  if (after.municipality !== before.municipality) changed.municipality = after.municipality;
  if (after.region_id !== before.region_id) changed.region_id = after.region_id;
  if (Object.keys(changed).length === 0) return null;
  // The name may not be sent empty (the server refuses null and ""); the schema checks the rest.
  if (changed.name === "") return { ok: false, fields: ["name"] };
  const parsed = zBranchPatch.safeParse(changed);
  return parsed.success ? { ok: true, body: parsed.data } : { ok: false, fields: fieldsOf(parsed.error.issues) };
}

export async function createBranch(body: BranchCreate): Promise<BranchDetail> {
  return (await apiFetch<BranchDetail>("/branches", { method: "POST", body: JSON.stringify(body), headers: JSON_HEADERS })).data;
}

export async function updateBranch(id: number, body: BranchPatch): Promise<BranchDetail> {
  return (await apiFetch<BranchDetail>(`/branches/${id}`, { method: "PATCH", body: JSON.stringify(body), headers: JSON_HEADERS })).data;
}

/** Deactivate (close), never delete: the branch gets no new case or license (409 while a case runs). */
export async function deactivateBranch(id: number): Promise<BranchDetail> {
  return updateBranch(id, { is_active: false });
}

export type SaveResult = { ok: true; branch: BranchDetail } | { ok: false; fields: BranchField[] };

/**
 * Check the form and save it: POST for a new branch, PATCH with the changed fields for an
 * existing one (nothing is sent when nothing changed). A refused field is returned, not sent;
 * a refusal from the server is thrown (ApiError with its Arabic message).
 */
export async function saveBranch(branch: BranchDetail | undefined, form: BranchForm): Promise<SaveResult> {
  if (!branch) {
    const checked = createBody(form);
    return checked.ok ? { ok: true, branch: await createBranch(checked.body) } : checked;
  }
  const checked = patchBody(branch, form);
  if (checked === null) return { ok: true, branch };
  return checked.ok ? { ok: true, branch: await updateBranch(branch.id, checked.body) } : checked;
}
