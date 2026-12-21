import { pageMetadata } from "@/lib/page-titles";
import { parseRouteId } from "@/lib/route-id";

import { LicenseUpload } from "./license-upload";

export const metadata = pageMetadata("/assets/upload");

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender (same as /cases/[id]).
export const instant = false;

/** Upload a certificate, review what was read, confirm. `?draft=` reopens a draft under review. */
export default async function LicenseUploadPage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const { draft } = await searchParams;
  return <LicenseUpload draftId={typeof draft === "string" ? parseRouteId(draft) : null} />;
}
