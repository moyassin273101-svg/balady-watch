import { NotFoundState } from "@/components/ui/not-found-state";
import { translate as t } from "@/i18n/provider";

/** `/assets/<not an id>` or a link without its branch and kind: the way back to the list. */
export default function AssetNotFound() {
  return <NotFoundState title={t("assetPage.notFound")} body={t("assetPage.notFoundBody")} href="/assets" linkLabel={t("intake.back")} />;
}
