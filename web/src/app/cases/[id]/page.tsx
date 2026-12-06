import { notFound } from "next/navigation";

import { CaseDetailClient } from "./case-detail-client";

// The app shell reads usePathname(), which is only available at runtime for this
// dynamic route; opt out of static prerendering instead of wrapping the layout.
export const instant = false;

export default async function CaseDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const caseId = Number(id);
  if (!Number.isInteger(caseId)) notFound();
  return <CaseDetailClient id={caseId} />;
}
