import { CaseTriggers } from "./case-triggers";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/admin/case-triggers");

export const instant = false;

export default function CaseTriggersPage() {
  return <CaseTriggers />;
}
