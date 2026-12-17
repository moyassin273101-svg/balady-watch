"use client";

import { findRoute } from "./api-contract";
import { logContractMismatch, logUnknownEnums } from "./contract-log";
import { parseTolerant } from "./enum-tolerance";
import { API_BASE, API_URL } from "./endpoints";
import { getAccessToken, getUserManager, renewSilently } from "./oidc";
import { parseRetryAfter, RATE_LIMITED_MESSAGE, RATE_LIMITED_STATUS, rateLimitMessage } from "./rate-limit";
import type { MeOut } from "@/types";

export { API_BASE, API_URL };

/**
 * An API failure carrying the HTTP status (0 = the server was not reached) and, for a 429,
 * the seconds of its `Retry-After` header (null when absent).
 */
export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter: number | null;
  /** The API's machine-readable `code` of a refusal a screen branches on (409/410), else null. */
  readonly code: string | null;

  constructor(status: number, message: string, retryAfter: number | null = null, code: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
    this.code = code;
  }
}

/**
 * The `code` of an error body (`ErrorOut.code`, api/errors.py ERROR_CODES), or null.
 * Only a short snake_case word is taken: screens compare it with fixed values.
 */
export function errorCode(body: unknown): string | null {
  if (!body || typeof body !== "object" || !("code" in body)) return null;
  const code = (body as { code: unknown }).code;
  return typeof code === "string" && /^[a-z][a-z0-9_]{0,63}$/.test(code) ? code : null;
}

const STATUS_MESSAGES: Record<number, string> = {
  400: "الطلب غير صالح.",
  401: "انتهت جلستك أو لم تسجّل الدخول. سجّل الدخول من جديد.",
  403: "ليس لديك صلاحية لعرض هذه البيانات.",
  404: "العنصر المطلوب غير موجود أو خارج نطاق صلاحيتك.",
  409: "تعارض في حالة العنصر، حدّث الصفحة وحاول مرة أخرى.",
  422: "البيانات المدخلة غير صحيحة.",
  429: RATE_LIMITED_MESSAGE,
  500: "حدث خطأ في الخادم. حاول مرة أخرى.",
};

export const SERVER_DOWN_MESSAGE =
  "تعذّر الاتصال بالخادم. تأكد من تشغيل الخادم ثم أعد المحاولة.";

/** Read the Arabic `detail` of a FastAPI error, falling back to a status-specific message. */
export function errorMessage(status: number, body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim() !== "") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      // Pydantic prefixes a validator's own (Arabic) message with "Value error, ".
      const msg = typeof first?.msg === "string" ? first.msg.replace(/^Value error, /, "").trim() : "";
      if (msg !== "") return msg;
    }
  }
  return STATUS_MESSAGES[status] ?? "تعذّر إكمال الطلب. حاول مرة أخرى.";
}

/** The server answered, but not in the shape the contract (openapi.json) promises. */
export const CONTRACT_MESSAGE =
  "تعذّر عرض البيانات لأن استجابة الخادم لا تطابق ما يتوقعه التطبيق. حدّث الصفحة، وإذا تكرّر الخطأ فأبلغ مسؤول النظام.";
/** A value the form let through does not fit the contract: nothing was sent. */
export const INVALID_INPUT_MESSAGE = "البيانات المدخلة غير صحيحة. راجع الحقول ثم أعد المحاولة.";

export interface ApiResponse<T> {
  data: T;
  /** X-Total-Count for list endpoints (null when the header is absent). */
  total: number | null;
  /** X-Next-Cursor of cursor lists (the audit log): the `cursor` of the next page, null on the last. */
  nextCursor?: number | null;
}

/** A positive integer header value, else null. */
function headerNumber(value: string | null): number | null {
  if (value === null || !/^[1-9]\d{0,9}$/.test(value)) return null;
  return Number(value);
}

async function readBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text === "") return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

/** The error of a failed response; a 429 says how many seconds to wait (`Retry-After`). */
function toApiError(response: Response, body: unknown): ApiError {
  if (response.status === RATE_LIMITED_STATUS) {
    const retryAfter = parseRetryAfter(response.headers.get("Retry-After"));
    if (retryAfter !== null) return new ApiError(response.status, rateLimitMessage(retryAfter), retryAfter);
  }
  return new ApiError(response.status, errorMessage(response.status, body), null, errorCode(body));
}

/** Clear the stored session and tell AuthProvider to show the sign-in screen. */
async function dropSession(): Promise<void> {
  const mgr = getUserManager();
  if (mgr) {
    try {
      await mgr.removeUser();
    } catch {
      // Storage cleanup failures must not hide the 401 from the caller.
    }
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("auth:unauthenticated"));
  }
}

async function send(path: string, init: RequestInit | undefined, token: string | null): Promise<Response> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Accept")) headers.set("Accept", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  try {
    return await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, SERVER_DOWN_MESSAGE);
  }
}

/**
 * Authenticated JSON request; throws ApiError with an Arabic message.
 *
 * On a 401 for a request that carried a token, the token is renewed silently (one renew
 * shared by every request that fails at the same time) and the request retried once. The session is cleared only when that retry also fails; a 401
 * for a request sent without a token never touches the stored session.
 *
 * A 429 is never repeated here: the error carries `retryAfter`, queries repeat once through
 * lib/query-retry.ts, and writes (complete, decide, upload, robot actions) show the message.
 *
 * Both directions are checked against the contract (lib/api-contract.ts): a JSON body that
 * does not fit is not sent (422), and an answer that does not fit is never returned.
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<ApiResponse<T>> {
  const known = findRoute(init?.method ?? "GET", path);
  if (!known) {
    // Not in the table: nothing is sent, so a write cannot happen with an unchecked answer.
    logContractMismatch("unlisted route", []);
    throw new ApiError(422, CONTRACT_MESSAGE);
  }
  // A route with a JSON body takes JSON text only: a missing body is checked too, and any
  // other kind of body (an object, a Blob, URLSearchParams) is refused. FormData is the one
  // exception, left to its caller (uploadEvidence checks its fields).
  const sent = init?.body ?? undefined;
  if (known.route.body && !(sent instanceof FormData)) {
    const isText = sent === undefined || typeof sent === "string";
    const json = typeof sent === "string" ? readJson(sent) : undefined;
    if (!isText || !known.route.body.safeParse(json).success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  }
  const response = await authorized(path, init);
  const body = await readBody(response);
  if (!response.ok) throw toApiError(response, body);

  const rawTotal = response.headers.get("X-Total-Count");
  const total = rawTotal === null ? null : Number(rawTotal);
  return {
    data: checked<T>(known, response.status, body),
    total: Number.isFinite(total) ? total : null,
    nextCursor: headerNumber(response.headers.get("X-Next-Cursor")),
  };
}

/** Send with the user's token; on a 401 renew it once and repeat, then end the session. */
async function authorized(path: string, init?: RequestInit): Promise<Response> {
  const token = await getAccessToken();
  let response = await send(path, init, token);
  if (response.status === 401 && token) {
    const renewed = await renewSilently();
    if (renewed) response = await send(path, init, renewed);
    if (response.status === 401) await dropSession();
  }
  return response;
}

/**
 * A file the API itself serves (the Excel import template): a GET of a listed route whose
 * answer is not JSON. The bytes are returned as they are; errors are the API's Arabic ones.
 */
export async function apiDownload(path: string): Promise<Blob> {
  const known = findRoute("GET", path);
  if (!known || known.route.response !== null) throw new ApiError(422, CONTRACT_MESSAGE);
  const response = await authorized(path, { headers: { Accept: "*/*" } });
  if (!response.ok) throw toApiError(response, await readBody(response));
  return response.blob();
}

function readJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

/**
 * The answer as the contract describes it (extra fields dropped), or a contract error.
 * Only an enum value the web does not know is let through as sent (lib/enum-tolerance.ts).
 */
function checked<T>(known: NonNullable<ReturnType<typeof findRoute>>, status: number, body: unknown): T {
  if (known.route.response === null) return null as T;
  const parsed = parseTolerant(known.route.response, body);
  if (!parsed.success) {
    logContractMismatch(known.name, parsed.issues);
    throw new ApiError(status, CONTRACT_MESSAGE);
  }
  logUnknownEnums(known.name, parsed.unknown);
  return parsed.data as T;
}

/** The signed-in user, their roles and permissions. */
export async function getMe(): Promise<MeOut> {
  const { data } = await apiFetch<MeOut>("/me");
  return data;
}

/** Build a query string, dropping empty values and repeating array values. */
export function buildQuery(params: Record<string, unknown>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) search.append(key, String(item));
    } else {
      search.set(key, String(value));
    }
  }
  const query = search.toString();
  return query === "" ? "" : `?${query}`;
}
