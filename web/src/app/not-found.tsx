import { NotFoundState } from "@/components/ui/not-found-state";
import { translate as t } from "@/i18n/provider";

/** Any URL the app does not have: Arabic, inside the app shell (not Next's English default). */
export default function NotFound() {
  return (
    <NotFoundState
      title={t("app.notFoundTitle")}
      body={t("app.notFoundBody")}
      href="/dashboard"
      linkLabel={t("app.notFoundHome")}
    />
  );
}
