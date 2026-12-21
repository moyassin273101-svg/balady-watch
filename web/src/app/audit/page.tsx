import { pageMetadata } from "@/lib/page-titles";

import { AuditLogPage } from "./audit-log-page";

export const metadata = pageMetadata("/audit");

export const instant = false;

export default function Page() {
  return <AuditLogPage />;
}
