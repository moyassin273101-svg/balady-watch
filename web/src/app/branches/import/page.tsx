import { MasterImport } from "./master-import";

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender (same as /cases/[id]).
export const instant = false;

/** The master sheet import: template → upload → preview → commit. */
export default function MasterImportPage() {
  return <MasterImport />;
}
