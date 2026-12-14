"use client";

import { ApiError, apiFetch } from "./api";
import { jsonBody } from "./human-tasks";
import { taskLinkForm } from "@/schemas/forms";
import type { TaskLinkOut } from "@/types";

/**
 * Email task links (`/tasks/open?token=…`, docs/API_CONTRACT_P2.md). The token is
 * one-time and bound to the email's recipient: it is only sent to POST /task-links/resolve,
 * never stored, logged or put in another URL.
 */

/** Error key for a failed resolve (403 someone else's, 404 unknown, 410 used or expired). */
export function linkErrorKey(status: number): string {
  switch (status) {
    case 403:
      return "taskLink.forbidden";
    case 404:
      return "taskLink.notFound";
    case 410:
      return "taskLink.expired";
    default:
      return "taskLink.failed";
  }
}

const resolved = new Map<string, Promise<TaskLinkOut>>();

/**
 * POST /task-links/resolve, once per token for the page's lifetime: React StrictMode runs
 * effects twice in development, and a second request would burn the link (410). Every
 * caller with the same token shares the first request's result, success or failure.
 */
export function resolveTaskLink(token: string): Promise<TaskLinkOut> {
  let pending = resolved.get(token);
  if (!pending) {
    pending = apiFetch<TaskLinkOut>("/task-links/resolve", jsonBody({ token })).then(({ data }) => data);
    resolved.set(token, pending);
  }
  return pending;
}

/** Where a resolved link leads: the task on its case page (the panel scrolls into view). */
export function taskHref(link: TaskLinkOut): string {
  return `/cases/${link.case_id}#task-${link.task_id}`;
}

/** The URL left in the address bar after a refused link: the same page without the token. */
export const LINK_PAGE = "/tasks/open";

export type LinkOutcome = { href: string } | { errorKey: string; detail: string | null };

/** Resolve a link into where to go, or the message to show (a server-down detail is kept). */
export async function openTaskLink(token: string): Promise<LinkOutcome> {
  if (token === "") return { errorKey: "taskLink.missing", detail: null };
  // A token the API could never accept (TaskLinkResolve: at most 200 characters) is not sent.
  if (!taskLinkForm.safeParse({ token }).success) return { errorKey: "taskLink.invalid", detail: null };
  try {
    return { href: taskHref(await resolveTaskLink(token)) };
  } catch (cause) {
    const status = cause instanceof ApiError ? cause.status : 0;
    const detail = status === 0 && cause instanceof Error ? cause.message : null;
    return { errorKey: linkErrorKey(status), detail };
  }
}
