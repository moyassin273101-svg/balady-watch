import { notFound } from "next/navigation";

import { parseRouteId } from "@/lib/route-id";

import { BranchPage } from "./branch-page";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/branches/[id]");

// AppShell (a client component) calls usePathname() outside <Suspense> (same as /cases/[id]).
export const instant = false;

export default async function BranchRoute({ params }: { params: Promise<{ id: string }> }) {
  const id = parseRouteId((await params).id);
  // Not an id the API could hold: the Arabic not-found page, no request.
  if (id === null) notFound();
  return <BranchPage id={id} />;
}
