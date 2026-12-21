import { AuditLogPage } from "./audit-log-page";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/audit");

export const instant = false;

export default function Page() {
  return <AuditLogPage />;
}
