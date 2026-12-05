"use client";

import { Refine } from "@refinedev/core";
import routerProvider from "@refinedev/nextjs-router/app";
import type { ReactNode } from "react";

import { i18nProvider } from "@/i18n/provider";
import { mockDataProvider } from "./mock-data-provider";

/** Resources backed by data today (mock). The other sidebar pages are placeholders. */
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
      dataProvider={mockDataProvider}
      i18nProvider={i18nProvider}
      resources={RESOURCES}
      options={{ disableTelemetry: true, syncWithLocation: false }}
    >
      {children}
    </Refine>
  );
}
