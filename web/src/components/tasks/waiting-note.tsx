"use client";

import { useTranslate } from "@refinedev/core";
import { Hourglass } from "lucide-react";

import type { WaitingTone } from "@/lib/masar-reply";

const TONE_CLASS: Record<WaitingTone, string> = {
  normal: "bg-canvas text-ink",
  escalated: "bg-danger-soft text-danger-ink",
};

/**
 * The API's waiting text of a Masar reply step («في انتظار إفادة مسار منذ N أيام»), shown as
 * sent. The tone is written next to it, so colour is never the only signal.
 */
export function WaitingNote({ text, tone }: { text: string; tone: WaitingTone }) {
  const t = useTranslate();
  return (
    <p className={`mt-3 flex flex-wrap items-center gap-2 rounded-lg px-3 py-2 text-sm ${TONE_CLASS[tone]}`}>
      <Hourglass className="size-4 shrink-0" aria-hidden />
      <span className="font-semibold">{t(`masarReply.tone.${tone}`)}:</span>
      <span>{text}</span>
    </p>
  );
}
