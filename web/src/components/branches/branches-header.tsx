"use client";

import { useTranslate } from "@refinedev/core";
import { FileSpreadsheet, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui/form-bits";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";

import { BranchFormDialog } from "./branch-form-dialog";

/**
 * Title of «الفروع», with «إضافة فرع» (`branches:manage`) and «استيراد الشيت الشامل»
 * (`imports:create`, the API's guard on /imports/master). Hidden buttons are for the screen
 * only: the server checks every write.
 */
export function BranchesHeader() {
  const t = useTranslate();
  const { user } = useAuth();
  const router = useRouter();
  const [adding, setAdding] = useState(false);
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{t("branches.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("branches.intro")}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {can(user?.permissions, "imports", "create") && (
          <Link href="/branches/import" className={BTN_SECONDARY}>
            <FileSpreadsheet className="size-4" aria-hidden />
            {t("masterImport.open")}
          </Link>
        )}
        {can(user?.permissions, "branches", "manage") && (
          <button type="button" onClick={() => setAdding(true)} className={BTN_PRIMARY}>
            <Plus className="size-4" aria-hidden />
            {t("branches.form.add")}
          </button>
        )}
      </div>
      {adding && <BranchFormDialog onSaved={(branch) => router.push(`/branches/${branch.id}`)} onClose={() => setAdding(false)} />}
    </header>
  );
}
