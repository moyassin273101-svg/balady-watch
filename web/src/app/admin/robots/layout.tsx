import type { ReactNode } from "react";

import { pageMetadata } from "@/lib/page-titles";

/* The page is a client component, so its tab title is set here. */
export const metadata = pageMetadata("/admin/robots");

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}