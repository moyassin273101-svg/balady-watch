import { pageMetadata } from "@/lib/page-titles";

import { RenewalVersions } from "./renewal-versions";

export const metadata = pageMetadata("/admin/renewal-versions");

export const instant = false;

export default function RenewalVersionsPage() {
  return <RenewalVersions />;
}
