import { pageMetadata } from "@/lib/page-titles";

import { ExpiryCalendar } from "./expiry-calendar";

export const metadata = pageMetadata("/calendar");

export const instant = false;

export default function Page() {
  return <ExpiryCalendar />;
}
