import { notFound } from "next/navigation";

import { parseRouteId } from "@/lib/route-id";

import { AssetPage } from "./asset-page";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/assets/[id]");

// AppShell (a client component) calls usePathname() outside <Suspense>, so this route
// must be allowed to block during prerender (same as /cases/[id]).
export const instant = false;

/** A code as the API accepts it in a query (`branch_code`, `kind`: at most 64 characters). */
function code(value: string | string[] | undefined): string | null {
  return typeof value === "string" && value !== "" && value.length <= 64 ? value : null;
}

/**
 * A license's page: `/assets/{id}?branch=…&kind=…`. The API has no GET /assets/{id}; the
 * license is found among the versions of its branch and kind, so both are part of the link.
 */
export default async function AssetRoute({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const assetId = parseRouteId((await params).id);
  const query = await searchParams;
  const branch = code(query.branch);
  const kind = code(query.kind);
  if (assetId === null || branch === null || kind === null) notFound();
  return <AssetPage id={assetId} branch={branch} kind={kind} />;
}
