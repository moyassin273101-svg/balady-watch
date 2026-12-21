"use client";

import { useTranslate } from "@refinedev/core";

import { assetStatusClass, assetStatusKey } from "@/lib/asset-status";

import { PILL } from "./status-pill";

/** A license's status pill in its own colour: suspended orange, cancelled red, unknown grey. */
export function AssetStatusBadge({ status }: { status: string }) {
  const t = useTranslate();
  return <span className={`${PILL} ${assetStatusClass(status)}`}>{t(assetStatusKey(status), status)}</span>;
}
