"use client";

import { apiFetch } from "./api";
import { apiTime } from "./datetime";
import { zRobotClientCreate } from "@/schemas/generated/zod.gen";
import type { RobotClientCreate, RobotClientIssued, RobotClientOut } from "@/types";

/**
 * The admin screen «توكنات الروبوتات» (docs/features/robot-clients.md): batch robot clients,
 * each with a token that reaches only its own `/rpa/batch/{action}` routes.
 *
 * Token rule: the token of a create or rotate answer lives only in the token dialog's state
 * (tokenReducer). It is never put in the list, a cache, storage, the URL or a log, and it is
 * never fetched again: the list endpoint has no token, and splitIssued drops it from the row.
 */

export const ROBOT_CLIENTS_PAGE = "/admin/robot-clients";

/** The actions the API allows, read from the generated contract (openapi.json). */
export const CLIENT_ACTIONS: readonly string[] = zRobotClientCreate.shape.actions.element.options;
export const DEFAULT_DAYS = 90;
/** The API's maximum validity (`RobotClientCreate.days`, `RobotClientRotate.days`). */
export const MAX_DAYS = 365;

const KEY_PATTERN = /^[a-z][a-z0-9_]+$/;
const KEY_MAX = 64;
const NAME_MAX = 200;

/** What the «إضافة توكن روبوت» form holds before saving. */
export interface ClientForm {
  key: string;
  display_name_ar: string;
  actions: string[];
  days: string;
}

export const EMPTY_FORM: ClientForm = { key: "", display_name_ar: "", actions: [], days: String(DEFAULT_DAYS) };

export type FormField = "key" | "display_name_ar" | "actions" | "days";
/** Field → i18n key of its Arabic message (`robotClients.errors.*`). */
export type FormErrors = Partial<Record<FormField, string>>;

/** The validity in days, or an error key: a whole number from 1 to MAX_DAYS. */
export function validDays(raw: string): { days: number } | { error: string } {
  const text = raw.trim();
  if (text === "") return { error: "robotClients.errors.daysRequired" };
  if (!/^\d+$/.test(text)) return { error: "robotClients.errors.daysWhole" };
  const days = Number(text);
  if (days < 1 || days > MAX_DAYS) return { error: "robotClients.errors.daysRange" };
  return { days };
}

function keyError(raw: string): string | null {
  const key = raw.trim();
  if (key === "") return "robotClients.errors.keyRequired";
  if (key.length < 2 || key.length > KEY_MAX) return "robotClients.errors.keyLength";
  if (!KEY_PATTERN.test(key)) return "robotClients.errors.keyPattern";
  return null;
}

function nameError(raw: string): string | null {
  const name = raw.trim();
  if (name === "") return "robotClients.errors.nameRequired";
  if (name.length > NAME_MAX) return "robotClients.errors.nameLength";
  return null;
}

/**
 * Check the form the way the API does (RobotClientCreate) and build the request body.
 * `body` is null when any field has an error.
 */
export function validateClientForm(form: ClientForm): { errors: FormErrors; body: RobotClientCreate | null } {
  const errors: FormErrors = {};
  const key = keyError(form.key);
  if (key) errors.key = key;
  const name = nameError(form.display_name_ar);
  if (name) errors.display_name_ar = name;
  const actions = form.actions.filter((action) => CLIENT_ACTIONS.includes(action));
  if (actions.length === 0) errors.actions = "robotClients.errors.actionsRequired";
  const days = validDays(form.days);
  if ("error" in days) errors.days = days.error;
  if (Object.keys(errors).length > 0 || "error" in days) return { errors, body: null };
  const body = {
    key: form.key.trim(),
    display_name_ar: form.display_name_ar.trim(),
    actions: [...new Set(actions)] as RobotClientCreate["actions"],
    days: days.days,
  };
  return { errors, body };
}

/** Add or remove an action from the form's choice. */
export function toggleAction(actions: readonly string[], action: string, on: boolean): string[] {
  const rest = actions.filter((item) => item !== action);
  return on ? [...rest, action] : rest;
}

export type ClientStatus = "active" | "revoked" | "expired";

/** «ملغي» once revoked; «منتهي» past its expiry; otherwise «نشط». */
export function clientStatus(client: Pick<RobotClientOut, "revoked_at" | "expires_at">, now: number = Date.now()): ClientStatus {
  if (client.revoked_at) return "revoked";
  const expires = apiTime(client.expires_at);
  return expires !== null && expires <= now ? "expired" : "active";
}

/** A token shown in the dialog: which client and whether it was created or rotated. */
export interface IssuedToken {
  key: string;
  token: string;
  kind: "created" | "rotated";
}

export type TokenAction = { type: "show"; issued: IssuedToken } | { type: "close" };

/**
 * The tokens waiting to be shown, in order; the dialog shows the first. Closing it forgets
 * that token. A second issue (a create and a rotate finishing together) waits its turn
 * instead of replacing a token the administrator has not saved yet.
 */
export function tokenReducer(state: readonly IssuedToken[], action: TokenAction): readonly IssuedToken[] {
  return action.type === "show" ? [...state, action.issued] : state.slice(1);
}

/** An issued answer split into the list row (no token) and the token for the dialog. */
export function splitIssued(issued: RobotClientIssued, kind: IssuedToken["kind"]): { client: RobotClientOut; token: IssuedToken } {
  // Only the token is taken out: no strict parse, so an action value newer than this build
  // (the contract allows new enum values) cannot lose a token the API has already issued.
  const { token, ...client } = issued;
  return { client, token: { key: issued.key, token, kind } };
}

/** Replace a row in place, or put a new one first. */
export function mergeClient(rows: readonly RobotClientOut[], saved: RobotClientOut): RobotClientOut[] {
  const index = rows.findIndex((row) => row.key === saved.key);
  if (index < 0) return [saved, ...rows];
  const next = [...rows];
  next[index] = saved;
  return next;
}

const base = "/admin/robot-clients";
const at = (key: string, verb: "rotate" | "revoke") => `${base}/${encodeURIComponent(key)}/${verb}`;

export async function listRobotClients(): Promise<RobotClientOut[]> {
  return (await apiFetch<RobotClientOut[]>(base)).data;
}

export async function createRobotClient(body: RobotClientCreate): Promise<RobotClientIssued> {
  return (await apiFetch<RobotClientIssued>(base, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } })).data;
}

export async function rotateRobotClient(key: string, days: number): Promise<RobotClientIssued> {
  const init = { method: "POST", body: JSON.stringify({ days }), headers: { "Content-Type": "application/json" } };
  return (await apiFetch<RobotClientIssued>(at(key, "rotate"), init)).data;
}

export async function revokeRobotClient(key: string): Promise<RobotClientOut> {
  return (await apiFetch<RobotClientOut>(at(key, "revoke"), { method: "POST" })).data;
}
