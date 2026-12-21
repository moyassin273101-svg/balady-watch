import type { ReactNode } from "react";

import { layoutMetadata } from "@/lib/page-titles";

/* The page is a client component, so its tab title is set here (and passed to the pages under it). */
export const metadata = layoutMetadata("/admin/robots");

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
