import { SearchX } from "lucide-react";
import Link from "next/link";

interface NotFoundStateProps {
  title: string;
  body: string;
  /** Where the user can go from here. */
  href: string;
  linkLabel: string;
}

/**
 * The not-found page of a route (`not-found.tsx`), rendered inside the root layout: the
 * app shell, Arabic and right-to-left like every other screen. Next's own default page is
 * English and unstyled.
 */
export function NotFoundState({ title, body, href, linkLabel }: NotFoundStateProps) {
  return (
    <section className="rounded-xl border border-dashed border-line bg-surface p-8 text-center">
      <SearchX className="mx-auto size-8 text-muted" aria-hidden />
      <h1 className="mt-3 text-xl font-bold text-ink">{title}</h1>
      <p className="mt-1 text-sm text-muted">{body}</p>
      <Link
        href={href}
        className="mt-4 inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-canvas"
      >
        {linkLabel}
      </Link>
    </section>
  );
}
