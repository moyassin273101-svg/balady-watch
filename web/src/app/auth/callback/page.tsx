"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { clearSigninLeftovers, getUserManager } from "@/lib/oidc";
import { safeReturnTo } from "@/lib/oidc-routes";

export default function AuthCallbackPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const userManager = getUserManager();
    if (!userManager) return;
    void (async () => {
      try {
        // The tokens go to memory; a client-side `replace` keeps this page's memory alive.
        const user = await userManager.signinRedirectCallback();
        clearSigninLeftovers();
        router.replace(safeReturnTo(user.state));
      } catch {
        clearSigninLeftovers();
        setError("تعذّر إكمال تسجيل الدخول. أعد المحاولة من صفحة الدخول.");
      }
    })();
  }, [router]);

  return (
    <div className="flex min-h-dvh items-center justify-center p-8 text-center">
      <p className={error ? "text-danger-ink" : "text-muted"}>
        {error ?? "جارٍ إكمال تسجيل الدخول…"}
      </p>
    </div>
  );
}
