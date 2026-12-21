import { pageMetadata } from "@/lib/page-titles";

import { BranchesPage } from "./branches-page";

export const metadata = pageMetadata("/branches");

export const instant = false;

export default function Page() {
  return <BranchesPage />;
}
