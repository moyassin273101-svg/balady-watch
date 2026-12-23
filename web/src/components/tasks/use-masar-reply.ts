"use client";

import { useTranslate } from "@refinedev/core";
import { useState } from "react";

import { riyadhClock, riyadhToday } from "@/lib/datetime";
import { confirmErrorMessage } from "@/lib/masar-branch";
import { checkReply, recordMasarReply, type ReplyForm, type ReplyIssue } from "@/lib/masar-reply";

/**
 * The manual reply form's state: the fields (the time starts at now on a Riyadh clock), their
 * problems after a submit, and the request. `already_recorded` keeps the dialog open with a
 * note; `recorded` calls `onDone` (the case or the list refreshes).
 */
export function useMasarReply(taskId: number, onDone: () => void) {
  const t = useTranslate();
  const [form, setForm] = useState<ReplyForm>(() => {
    const now = new Date();
    return { closure: "", text: "", day: riyadhToday(now), time: riyadhClock(now) };
  });
  const [issues, setIssues] = useState<ReplyIssue>({});
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [repeated, setRepeated] = useState(false);

  const edit = (change: Partial<ReplyForm>): void => {
    setForm((old) => ({ ...old, ...change }));
    setError(null);
  };
  const submit = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    const checked = checkReply(form, new Date());
    if ("issues" in checked) return setIssues(checked.issues);
    setIssues({});
    setPending(true);
    setError(null);
    try {
      const result = await recordMasarReply(taskId, checked.body);
      if (result.verdict === "already_recorded") return (setRepeated(true), setPending(false));
    } catch (cause) {
      setError(confirmErrorMessage(cause, t("masarReply.errors.generic")));
      setPending(false);
      return;
    }
    onDone();
  };
  return { form, edit, issues, pending, error, repeated, submit };
}
