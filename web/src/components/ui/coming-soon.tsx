import { Construction } from "lucide-react";

import { translate as t } from "@/i18n/provider";

export function ComingSoon({ titleKey }: { titleKey: string }) {
  return (
    <section>
      <h1 className="text-2xl font-bold">{t(titleKey)}</h1>
      <div className="mt-6 flex flex-col items-center gap-3 rounded-xl border border-dashed border-line bg-surface p-12 text-center">
        <Construction className="size-10 text-muted" aria-hidden />
        <p className="text-lg font-semibold">{t("app.comingSoon")}</p>
        <p className="text-sm text-muted">{t("app.comingSoonBody")}</p>
      </div>
    </section>
  );
}
