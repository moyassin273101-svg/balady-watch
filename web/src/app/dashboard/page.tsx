import { LicenseDashboardPage } from "./license-dashboard";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/dashboard");

export const instant = false;

export default function DashboardPage() {
  return <LicenseDashboardPage />;
}
