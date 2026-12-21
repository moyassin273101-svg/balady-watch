import type { Metadata } from "next";
import { Readex_Pro } from "next/font/google";
import { Suspense } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { DEFAULT_LOCALE, LOCALES, translate as t } from "@/i18n/provider";
import { rootTitle } from "@/lib/page-titles";
import { AuthProvider } from "@/providers/auth-provider";
import { RefineProvider } from "@/providers/refine-provider";
import "./globals.css";

/* Self-hosted by next/font at build time: no request to a font CDN at run time. */
const readexPro = Readex_Pro({
  variable: "--font-readex-pro",
  subsets: ["arabic", "latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: rootTitle(),
  description: t("app.tagline"),
  icons: { icon: "/brand/deraah-mark.svg", apple: "/brand/deraah-mark.svg" },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    /*
     * Browser extensions can add classes (e.g. rtl-enabled) to <html> before hydration.
     * This suppresses only that element's attribute warning, not its children's.
     */
    <html
      lang={DEFAULT_LOCALE}
      dir={LOCALES[DEFAULT_LOCALE].dir}
      className={`${readexPro.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <body className="min-h-full bg-canvas font-sans text-ink">
        <AuthProvider>
          <AppShell>
            <Suspense fallback={<p className="text-muted">{t("app.loading")}</p>}>
              <RefineProvider>{children}</RefineProvider>
            </Suspense>
          </AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}
