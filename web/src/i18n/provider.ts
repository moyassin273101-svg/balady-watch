import type { I18nProvider } from "@refinedev/core";

import ar from "./ar.json";
import en from "./en.json";

/** Arabic is the default and the only complete locale; English is filled in later. */
export const DEFAULT_LOCALE = "ar";
export const LOCALES = { ar: { dir: "rtl" }, en: { dir: "ltr" } } as const;
export type Locale = keyof typeof LOCALES;

type Messages = { [key: string]: string | Messages };
const MESSAGES: Record<Locale, Messages> = { ar, en };

function lookup(messages: Messages, key: string): string | undefined {
  let node: string | Messages | undefined = messages;
  for (const part of key.split(".")) {
    if (typeof node !== "object" || node === null) return undefined;
    node = node[part];
  }
  return typeof node === "string" ? node : undefined;
}

function interpolate(template: string, params: Record<string, unknown>): string {
  return template.replace(/\{\{\s*(\w+)\s*\}\}/g, (match, name: string) =>
    name in params ? String(params[name]) : match,
  );
}

let currentLocale: Locale = DEFAULT_LOCALE;

/** Translate a dotted key; falls back to Arabic, then to defaultMessage, then the key. */
export function translate(key: string, options?: unknown, defaultMessage?: string): string {
  const params = typeof options === "object" && options !== null ? (options as Record<string, unknown>) : {};
  const fallback = typeof options === "string" ? options : defaultMessage;
  const message =
    lookup(MESSAGES[currentLocale], key) ?? lookup(MESSAGES[DEFAULT_LOCALE], key) ?? fallback ?? key;
  return interpolate(message, params);
}

export const i18nProvider: I18nProvider = {
  translate,
  changeLocale: (locale: string) => {
    if (locale in LOCALES) currentLocale = locale as Locale;
  },
  getLocale: () => currentLocale,
};
