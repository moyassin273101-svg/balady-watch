"use client";

import { useTranslate } from "@refinedev/core";
import { ListTodo } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LoadingState } from "@/components/ui/screen-state";
import { LINK_PAGE, openTaskLink } from "@/lib/task-links";

type Failure = { errorKey: string; detail: string | null };

/**
 * Resolves an email link's one-time token and replaces the URL, so the token does not stay
 * in the address bar or the history: with the task on its case page, or, when the link is
 * refused (403 someone else's, 404 unknown, 410 used or expired), with /tasks/open alone
 * while the message stays on screen with a link to "مهامي". AppShell signs the user in
 * first and the sign-in returns to this same URL (lib/oidc-routes.ts returnPath).
 */
export function TaskLinkOpener({ token }: { token: string }) {
  const t = useTranslate();
  const router = useRouter();
  const [failure, setFailure] = useState<Failure | null>(null);

  useEffect(() => {
    let active = true;
    void openTaskLink(token).then((outcome) => {
      if (!active) return;
      if ("href" in outcome) {
        router.replace(outcome.href);
        return;
      }
      setFailure(outcome);
      // Drop the token from the URL without a navigation, so the message state is kept.
      if (window.location.search !== "") window.history.replaceState(null, "", LINK_PAGE);
    });
    return () => {
      active = false;
    };
  }, [token, router]);

  if (!failure) return <LoadingState label={t("taskLink.opening")} />;
  return (
    <section className="mx-auto max-w-lg rounded-xl border border-line bg-surface p-6 text-center">
      <h1 className="text-lg font-bold">{t("taskLink.title")}</h1>
      <p role="alert" className="mt-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
        {t(failure.errorKey)}
      </p>
      {failure.detail && <p className="mt-2 text-xs text-muted">{failure.detail}</p>}
      <Link href="/tasks" className="mt-5 inline-flex items-center gap-2 rounded-[10px] bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark">
        <ListTodo className="size-4" aria-hidden />
        {t("taskLink.toMyTasks")}
      </Link>
    </section>
  );
}
