"use client";

import { useTranslate } from "@refinedev/core";

import { assetStatusClass, assetStatusKey } from "@/lib/asset-status";

/** A license's status with its own colour: suspended orange, cancelled red, unknown grey. */
export function AssetStatusBadge({ status }: { status: string }) {
  const t = useTranslate();
  return (
    <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${assetStatusClass(status)}`}>
      {t(assetStatusKey(status), status)}
    </span>
  );
}
