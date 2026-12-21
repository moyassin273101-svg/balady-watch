import { ComingSoon } from "@/components/ui/coming-soon";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/admin");

export default function Page() {
  return <ComingSoon titleKey="nav.admin" />;
}
