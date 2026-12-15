import { notFound } from "next/navigation";

import { BRANCH_CODE } from "@/lib/branch-profile";

import { BranchPage } from "./branch-page";

// AppShell (a client component) calls usePathname() outside <Suspense> (same as /cases/[id]).
export const instant = false;

function decoded(raw: string): string {
  try {
    return decodeURIComponent(raw);
  } catch {
    return "";
  }
}

export default async function BranchRoute({ params }: { params: Promise<{ code: string }> }) {
  const code = decoded((await params).code);
  // Not a code the API could hold: the Arabic not-found page, no request.
  if (!BRANCH_CODE.test(code)) notFound();
  return <BranchPage code={code} />;
}
