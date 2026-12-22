import { ApiError, apiFetch } from "@/lib/api";
import { zRenewalVersionSet } from "@/schemas/generated/zod.gen";
import type { RenewalVersionOut } from "@/types";

/** GET /admin/renewal-versions: the kinds that have more than one renewal version. */
export async function listRenewalVersions(): Promise<RenewalVersionOut[]> {
  const { data } = await apiFetch<RenewalVersionOut[]>("/admin/renewal-versions");
  return data;
}

/**
 * PUT /admin/renewal-versions/{kind}: the version new cases of the kind use. Open cases keep
 * theirs. A 409 lists, in Arabic, the account or robots the version still needs.
 */
export async function setRenewalVersion(kind: string, version: number): Promise<RenewalVersionOut> {
  const body = zRenewalVersionSet.parse({ version });
  const { data } = await apiFetch<RenewalVersionOut>(`/admin/renewal-versions/${encodeURIComponent(kind)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return data;
}

/** The versions offered, newest first, each marked when it is the current one or the default. */
export function versionChoices(row: RenewalVersionOut): { version: number; current: boolean; isDefault: boolean }[] {
  return [...row.versions]
    .sort((a, b) => b - a)
    .map((version) => ({ version, current: version === row.version, isDefault: version === row.default }));
}

/**
 * Why a switch was refused: the API's Arabic detail for 403, 404, 409 and 422, else the
 * generic message. `setup` is a 409 (the version still needs the Masar account or a batch
 * robot): the screen links to /admin/robots. The detail is shown as sent; the API gives
 * the missing items only inside that text, so they are not split into a list here.
 */
export function versionRefusal(cause: unknown, generic: string): { message: string; setup: boolean } {
  if (cause instanceof ApiError && [403, 404, 409, 422].includes(cause.status) && cause.message) {
    return { message: cause.message, setup: cause.status === 409 };
  }
  return { message: generic, setup: false };
}
