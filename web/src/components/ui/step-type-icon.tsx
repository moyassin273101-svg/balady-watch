import { Bot, CircleCheck, ShieldCheck, User } from "lucide-react";

import type { StepType } from "@/types";

const ICONS = { robot: Bot, human: User, approval: CircleCheck, agent_check: ShieldCheck } as const;

export function StepTypeIcon({ type, className = "size-4" }: { type: StepType; className?: string }) {
  const Icon = ICONS[type];
  return <Icon className={className} aria-hidden />;
}
