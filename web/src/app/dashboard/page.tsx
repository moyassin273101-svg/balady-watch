import { pageMetadata } from "@/lib/page-titles";

import { LicenseDashboardPage } from "./license-dashboard";

export const metadata = pageMetadata("/dashboard");

export const instant = false;

export default function DashboardPage() {
  return <LicenseDashboardPage />;
}
