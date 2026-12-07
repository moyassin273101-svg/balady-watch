import type { Metadata } from "next";
import { IBM_Plex_Sans_Arabic } from "next/font/google";
import { Suspense } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { DEFAULT_LOCALE, LOCALES, translate as t } from "@/i18n/provider";
import { AuthProvider } from "@/providers/auth-provider";
import { RefineProvider } from "@/providers/refine-provider";
import "./globals.css";

const plexArabic = IBM_Plex_Sans_Arabic({
  variable: "--font-plex-arabic",
  subsets: ["arabic", "latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const metadata: Metadata = {
  title: t("app.name"),
  description: t("app.tagline"),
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
      className={`${plexArabic.variable} h-full antialiased`}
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
