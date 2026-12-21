import { pageMetadata } from "@/lib/page-titles";

import { TaskLinkOpener } from "./task-link-opener";

export const metadata = pageMetadata("/tasks/open");

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender (same as /cases/[id]).
export const instant = false;

/** The email link `/tasks/open?token=…`: AppShell signs the user in first, then the token is resolved. */
export default async function TaskLinkPage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const { token } = await searchParams;
  return <TaskLinkOpener token={typeof token === "string" ? token : ""} />;
}
