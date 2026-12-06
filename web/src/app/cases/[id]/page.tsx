import { notFound } from "next/navigation";

import { CaseDetailClient } from "./case-detail-client";

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender. `instant = false` permits that blocking
// route; it does not disable prerendering or streaming.
export const instant = false;

export default async function CaseDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const caseId = Number(id);
  if (!Number.isInteger(caseId)) notFound();
  return <CaseDetailClient id={caseId} />;
}
