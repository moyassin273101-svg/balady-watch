import { notFound } from "next/navigation";

import { parseRouteId } from "@/lib/route-id";

import { CaseDetailClient } from "./case-detail-client";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/cases/[id]");

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender. `instant = false` permits that blocking
// route; it does not disable prerendering or streaming.
export const instant = false;

export default async function CaseDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  // Not an id the API can hold ("abc", "0", "1e3"): the Arabic not-found page, no request.
  const caseId = parseRouteId(id);
  if (caseId === null) notFound();
  return <CaseDetailClient id={caseId} />;
}
