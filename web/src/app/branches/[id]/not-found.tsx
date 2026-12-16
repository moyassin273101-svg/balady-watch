import { NotFoundState } from "@/components/ui/not-found-state";
import { translate as t } from "@/i18n/provider";

export default function BranchNotFound() {
  return <NotFoundState title={t("branches.notFound")} body={t("branches.notFoundBody")} href="/branches" linkLabel={t("branches.back")} />;
}
