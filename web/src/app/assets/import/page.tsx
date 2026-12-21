import { pageMetadata } from "@/lib/page-titles";

import { LicenseImport } from "./license-import";

export const metadata = pageMetadata("/assets/import");

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender (same as /cases/[id]).
export const instant = false;

/** Excel import of licenses: template → upload → preview → commit. */
export default function LicenseImportPage() {
  return <LicenseImport />;
}
