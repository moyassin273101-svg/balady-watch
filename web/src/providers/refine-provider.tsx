"use client";

import { Refine } from "@refinedev/core";
import routerProvider from "@refinedev/nextjs-router/app";
import type { ReactNode } from "react";

import { i18nProvider } from "@/i18n/provider";
import { QUERY_RETRY_OPTIONS } from "@/lib/query-retry";
import { dataProvider } from "./hybrid-data-provider";

/** Resources backed by data today. The other sidebar pages are placeholders. */
const RESOURCES = [
  { name: "tasks", list: "/tasks" },
  { name: "cases", list: "/cases" },
  { name: "assets", list: "/assets" },
  { name: "branches", list: "/branches" },
];

export function RefineProvider({ children }: { children: ReactNode }) {
  return (
    <Refine
      routerProvider={routerProvider}
      dataProvider={dataProvider}
      i18nProvider={i18nProvider}
      resources={RESOURCES}
      options={{
        disableTelemetry: true,
        syncWithLocation: false,
        // Retry only network failures and 5xx, and a 429 once after its Retry-After; any other
        // 4xx (e.g. 404 out of scope) shows at once. Mutations are never repeated.
        reactQuery: {
          clientConfig: {
            defaultOptions: {
              queries: QUERY_RETRY_OPTIONS,
              mutations: { retry: false },
            },
          },
        },
      }}
    >
      {children}
    </Refine>
  );
}
