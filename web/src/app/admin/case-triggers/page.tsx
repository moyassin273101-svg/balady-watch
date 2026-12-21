import { pageMetadata } from "@/lib/page-titles";

import { CaseTriggers } from "./case-triggers";

export const metadata = pageMetadata("/admin/case-triggers");

export const instant = false;

export default function CaseTriggersPage() {
  return <CaseTriggers />;
}
