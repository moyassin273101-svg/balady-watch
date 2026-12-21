import { pageMetadata } from "@/lib/page-titles";

import { MasterImport } from "./master-import";

export const metadata = pageMetadata("/branches/import");

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender (same as /cases/[id]).
export const instant = false;

/** The master sheet import: template → upload → preview → commit. */
export default function MasterImportPage() {
  return <MasterImport />;
}
