import { ComingSoon } from "@/components/ui/coming-soon";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/calendar");

export default function Page() {
  return <ComingSoon titleKey="nav.calendar" />;
}
