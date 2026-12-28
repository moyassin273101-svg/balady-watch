"use client";

import { useTranslate } from "@refinedev/core";

import { BTN_DANGER, BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import { Modal } from "@/components/ui/modal";

/** Asked before a run is cancelled: the robot may go on for a moment, the portal action may be half-done. */
export function CancelRunDialog({ name, onConfirm, onClose }: {
  name: string;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const t = useTranslate();
  return (
    <Modal labelledBy="robot-cancel-title" pending={false} onClose={onClose}>
      <h2 id="robot-cancel-title" className="text-lg font-bold">
        {t("robot.cancelConfirm.title", { name })}
      </h2>
      <div className="mt-3">
        <Notice tone="warning">{t("robot.cancelConfirm.body")}</Notice>
      </div>
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onClose} className={BTN_SECONDARY}>
          {t("robot.cancelConfirm.back")}
        </button>
        <button type="button" onClick={onConfirm} className={BTN_DANGER}>
          {t("robot.cancelConfirm.confirm")}
        </button>
      </div>
    </Modal>
  );
}
