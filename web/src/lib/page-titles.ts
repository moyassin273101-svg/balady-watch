import type { Metadata } from "next";

import { translate as t } from "@/i18n/provider";

/**
 * The name each page puts first in the browser tab: "<page> | متابعة التراخيص | درعة".
 * A page the map leaves out (the sign-in callbacks, not found) shows the app's name alone.
 */
export const PAGE_TITLE_KEYS = {
  "/dashboard": "nav.dashboard",
  "/cases": "nav.cases",
  "/cases/[id]": "pageTitles.case",
  "/tasks": "nav.tasks",
  "/tasks/open": "nav.tasks",
  "/assets": "nav.assets",
  "/assets/[id]": "pageTitles.asset",
  "/assets/upload": "intake.title",
  "/assets/import": "licenseImport.title",
  "/branches": "nav.branches",
  "/branches/[id]": "pageTitles.branch",
  "/branches/import": "masterImport.title",
  "/robots": "nav.robots",
  "/robot-console": "nav.robotConsole",
  "/calendar": "nav.calendar",
  "/reports": "nav.reports",
  "/audit": "nav.audit",
  "/admin": "nav.admin",
  "/admin/robots": "nav.manageRobots",
  "/admin/robot-clients": "nav.robotClients",
  "/admin/case-triggers": "nav.caseTriggers",
  "/admin/renewal-versions": "nav.renewalVersions",
} as const;

export type TitledRoute = keyof typeof PAGE_TITLE_KEYS;

/** The root layout's title: the app's name, and the template every page's name goes into. */
export function rootTitle(): { default: string; template: string } {
  const name = t("app.name");
  return { default: name, template: `%s | ${name}` };
}

/** A page's `metadata`: its name, which Next puts into the root layout's template. */
export function pageMetadata(route: TitledRoute): Metadata {
  return { title: t(PAGE_TITLE_KEYS[route]) };
}

/**
 * The `metadata` of a layout that names a client page. A layout's plain title would stop the
 * root template from reaching the pages under it (/assets/[id] showed its name alone), so the
 * layout passes the same template down.
 */
export function layoutMetadata(route: TitledRoute): Metadata {
  return { title: { default: t(PAGE_TITLE_KEYS[route]), template: rootTitle().template } };
}
