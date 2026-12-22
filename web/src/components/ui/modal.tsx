"use client";

import { useLayoutEffect, useRef, type ReactNode } from "react";

/**
 * A native modal `<dialog>` opened on mount. Escape closes it unless a request is pending;
 * `labelledBy` is the id of its heading. Callers dismiss it by unmounting it: removing an open
 * dialog skips the browser's focus restoration, so the cleanup closes it first and puts the
 * focus back on the element that opened it (Cancel, Escape and completion alike).
 */
export function Modal({ labelledBy, pending, onClose, children }: {
  labelledBy: string;
  pending: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (dialog && !dialog.open) dialog.showModal();
    return () => {
      if (dialog?.open) dialog.close();
      if (opener?.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), pending || onClose())}
      aria-labelledby={labelledBy}
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      {children}
    </dialog>
  );
}
