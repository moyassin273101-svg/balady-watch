"use client";

import { useEffect } from "react";

import { getUserManager } from "@/lib/oidc";

/** Hidden iframe target for oidc-client-ts automatic silent renew. Renders nothing. */
export default function SilentCallbackPage() {
  useEffect(() => {
    const userManager = getUserManager();
    void userManager?.signinSilentCallback();
  }, []);

  return null;
}
