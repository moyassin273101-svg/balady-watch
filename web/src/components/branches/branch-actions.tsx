"use client";

import { useTranslate } from "@refinedev/core";
import { Pencil, PowerOff } from "lucide-react";
import { useState } from "react";

import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";
import type { BranchDetail } from "@/types";

import { BranchFormDialog } from "./branch-form-dialog";
import { DeactivateDialog } from "./deactivate-dialog";

/**
 * «تعديل» and «تعطيل» on the branch page, shown only with `branches:manage`. Hiding them is
 * for the screen only: the server checks the permission and the region on every write.
 */
export function BranchActions({ branch, onChanged }: { branch: BranchDetail; onChanged: () => void }) {
  const t = useTranslate();
  const { user } = useAuth();
  const [open, setOpen] = useState<"edit" | "deactivate" | null>(null);
  if (!can(user?.permissions, "branches", "manage")) return null;
  const done = (): void => {
    setOpen(null);
    onChanged();
  };
  return (
    <div className="ms-auto flex flex-wrap items-center gap-2">
      <button type="button" onClick={() => setOpen("edit")} className={BTN_SECONDARY}>
        <Pencil className="size-4" aria-hidden />
        {t("branches.form.edit")}
      </button>
      {branch.is_active && (
        <button type="button" onClick={() => setOpen("deactivate")} className={`${BTN_SECONDARY} text-danger-ink`}>
          <PowerOff className="size-4" aria-hidden />
          {t("branches.deactivate.open")}
        </button>
      )}
      {open === "edit" && <BranchFormDialog branch={branch} onSaved={done} onClose={() => setOpen(null)} />}
      {open === "deactivate" && <DeactivateDialog branch={branch} onDone={done} onClose={() => setOpen(null)} />}
    </div>
  );
}
