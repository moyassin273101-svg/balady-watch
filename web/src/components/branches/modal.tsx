"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** A modal `<dialog>` that opens on mount; Escape closes it unless an action is pending. */
export function Modal({ titleId, pending, onClose, children }: { titleId: string; pending: boolean; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), pending || onClose())}
      aria-labelledby={titleId}
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      {children}
    </dialog>
  );
}
