import { Bot, Circle, CircleCheck, ShieldCheck, User, type LucideIcon } from "lucide-react";

import type { StepType } from "@/types";

const ICONS = { robot: Bot, human: User, approval: CircleCheck, agent_check: ShieldCheck } as const;

export function StepTypeIcon({ type, className = "size-4" }: { type: StepType; className?: string }) {
  // A step type the web does not know yet gets a neutral icon instead of breaking the page.
  const Icon: LucideIcon = (ICONS as Record<string, LucideIcon | undefined>)[type] ?? Circle;
  return <Icon className={className} aria-hidden />;
}
