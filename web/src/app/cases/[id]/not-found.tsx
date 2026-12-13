import { NotFoundState } from "@/components/ui/not-found-state";
import { translate as t } from "@/i18n/provider";

/** `/cases/<not an id>`: the same text as a case the API does not show, and the way back. */
export default function CaseNotFound() {
  return (
    <NotFoundState
      title={t("caseDetail.notFound")}
      body={t("caseDetail.notFoundBody")}
      href="/cases"
      linkLabel={t("caseDetail.back")}
    />
  );
}
