import { CaseBoard } from "./case-board";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/cases");

export default function CasesPage() {
  return <CaseBoard />;
}
