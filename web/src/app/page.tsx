import { redirect } from "next/navigation";

// This page only redirects to /dashboard, so a navigation into it can never
// produce an "instant" UI. Opt out of instant navigation validation.
export const instant = false;

export default function Home() {
  redirect("/dashboard");
}
