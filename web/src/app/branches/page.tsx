import { BranchesPage } from "./branches-page";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/branches");

export const instant = false;

export default function Page() {
  return <BranchesPage />;
}
