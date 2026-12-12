"use client";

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

  constructor(status: number, message: string, retryAfter: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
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
      if (typeof first?.msg === "string" && first.msg.trim() !== "") return first.msg;
    }
  }
  return STATUS_MESSAGES[status] ?? "تعذّر إكمال الطلب. حاول مرة أخرى.";
}

export interface ApiResponse<T> {
  data: T;
  /** X-Total-Count for list endpoints (null when the header is absent). */
  total: number | null;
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
  return new ApiError(response.status, errorMessage(response.status, body));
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
  headers.set("Accept", "application/json");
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
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<ApiResponse<T>> {
  const token = await getAccessToken();
  let response = await send(path, init, token);

  if (response.status === 401 && token) {
    const renewed = await renewSilently();
    if (renewed) response = await send(path, init, renewed);
    if (response.status === 401) await dropSession();
  }

  const body = await readBody(response);
  if (!response.ok) throw toApiError(response, body);

  const rawTotal = response.headers.get("X-Total-Count");
  const total = rawTotal === null ? null : Number(rawTotal);
  return { data: body as T, total: Number.isFinite(total) ? total : null };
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
