import Image from "next/image";

import { translate as t } from "@/i18n/provider";

/**
 * The sign-in screen (Deraah brand): a 960×560 card, the brand panel (420px, white logo) on
 * the start side and the sign-in column on the other. The user name and password are typed
 * on Keycloak's page: «دخول» only starts that login.
 */
export function SignInScreen({ error, onLogin }: { error: string | null; onLogin: () => void | Promise<void> }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas p-4 lg:p-8">
      <div className="flex w-full max-w-[960px] flex-col overflow-hidden rounded-xl border border-line bg-surface shadow-sm md:min-h-[560px] md:flex-row">
        <section className="flex flex-col justify-center gap-4 bg-brand p-8 text-white md:w-[420px] md:shrink-0 md:p-12">
          <Image src="/brand/deraah-logo-white.svg" alt={t("auth.logoAlt")} width={137} height={60} priority />
          <h1 className="text-[22px] font-semibold">{t("auth.brandTitle")}</h1>
          <p className="text-sm leading-relaxed text-white/90">{t("auth.brandBody")}</p>
        </section>
        <section className="flex flex-1 flex-col justify-center p-8 md:p-12">
          <div className="mx-auto w-full max-w-sm">
            <h2 className="text-2xl font-bold text-ink">{t("auth.title")}</h2>
            <p className="mt-2 text-sm text-muted">{t("auth.subtitle")}</p>
            {error && (
              <p role="alert" className="mt-4 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
                {error}
              </p>
            )}
            <button
              type="button"
              onClick={() => void onLogin()}
              className="mt-8 w-full rounded-[10px] bg-brand px-4 py-3 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              {t("auth.login")}
            </button>
            <p className="mt-4 text-xs text-muted">{t("auth.provider")}</p>
          </div>
        </section>
      </div>
    </div>
  );
}
