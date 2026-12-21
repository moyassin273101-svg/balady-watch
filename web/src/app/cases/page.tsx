import { pageMetadata } from "@/lib/page-titles";

import { CaseBoard } from "./case-board";

export const metadata = pageMetadata("/cases");

export default function CasesPage() {
  return <CaseBoard />;
}
