"use client";

import { useTranslate } from "@refinedev/core";
import { ListTodo } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { linkErrorKey, resolveTaskLink, taskHref } from "@/lib/human-tasks";

/**
 * Resolves an email link's one-time token (POST /task-links/resolve) and replaces the URL
 * with the task on its case page, so the token does not stay in the history. A refused link
 * (403 someone else's, 404 unknown, 410 used or expired) shows why, with a link to "مهامي".
 */
export function TaskLinkOpener({ token }: { token: string }) {
  const t = useTranslate();
  const router = useRouter();
  const [failure, setFailure] = useState<{ key: string; detail: string | null } | null>(null);

  useEffect(() => {
    if (token === "") return;
    let active = true;
    resolveTaskLink(token).then(
      (link) => {
        if (active) router.replace(taskHref(link));
      },
      (cause: unknown) => {
        if (!active) return;
        const status = cause instanceof ApiError ? cause.status : 0;
        const detail = cause instanceof Error ? cause.message : null;
        setFailure({ key: linkErrorKey(status), detail: status === 0 ? detail : null });
      },
    );
    return () => {
      active = false;
    };
  }, [token, router]);

  const error = token === "" ? { key: "taskLink.missing", detail: null } : failure;
  if (!error) return <p className="text-muted">{t("taskLink.opening")}</p>;
  return (
    <section className="mx-auto max-w-lg rounded-xl border border-line bg-surface p-6 text-center">
      <h1 className="text-lg font-bold">{t("taskLink.title")}</h1>
      <p role="alert" className="mt-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
        {t(error.key)}
      </p>
      {error.detail && <p className="mt-2 text-xs text-muted">{error.detail}</p>}
      <Link href="/tasks" className="mt-5 inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:opacity-90">
        <ListTodo className="size-4" aria-hidden />
        {t("taskLink.toMyTasks")}
      </Link>
    </section>
  );
}
