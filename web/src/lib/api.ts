"use client";

import { getAccessToken, getUserManager } from "./oidc";
import type { MeOut } from "@/types";

/** The FastAPI base URL; the API contract is ../openapi.json. */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

/** An API failure carrying the HTTP status (0 = the server was not reached). */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const STATUS_MESSAGES: Record<number, string> = {
  400: "الطلب غير صالح.",
  401: "انتهت جلستك أو لم تسجّل الدخول. سجّل الدخول من جديد.",
  403: "ليس لديك صلاحية لعرض هذه البيانات.",
  404: "العنصر المطلوب غير موجود أو خارج نطاق صلاحيتك.",
  409: "تعارض في حالة العنصر، حدّث الصفحة وحاول مرة أخرى.",
  422: "البيانات المدخلة غير صحيحة.",
  500: "حدث خطأ في الخادم. حاول مرة أخرى.",
};

export const SERVER_DOWN_MESSAGE =
  "تعذّر الاتصال بالخادم. تأكد من تشغيل الخادم ثم أعد المحاولة.";

/** Read the Arabic `detail` of a FastAPI error, falling back to a status-specific message. */
function errorMessage(status: number, body: unknown): string {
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

/** Renew the access token silently; null when Keycloak no longer has a session. */
async function renewToken(): Promise<string | null> {
  const mgr = getUserManager();
  if (!mgr) return null;
  try {
    const user = await mgr.signinSilent();
    return user?.access_token ?? null;
  } catch {
    return null;
  }
}

async function send(path: string, init: RequestInit | undefined, token: string | null): Promise<Response> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  try {
    return await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, SERVER_DOWN_MESSAGE);
  }
}

/**
 * Authenticated JSON request; throws ApiError with an Arabic message.
 *
 * On a 401 for a request that carried a token, the token is renewed silently and the
 * request retried once. The session is cleared only when that retry also fails; a 401
 * for a request sent without a token never touches the stored session.
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<ApiResponse<T>> {
  const token = await getAccessToken();
  let response = await send(path, init, token);

  if (response.status === 401 && token) {
    const renewed = await renewToken();
    if (renewed) response = await send(path, init, renewed);
    if (response.status === 401) await dropSession();
  }

  const body = await readBody(response);
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, body));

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
