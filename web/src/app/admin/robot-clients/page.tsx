import { pageMetadata } from "@/lib/page-titles";

import { RobotClients } from "./robot-clients";

export const metadata = pageMetadata("/admin/robot-clients");

export const instant = false;

export default function RobotClientsPage() {
  return <RobotClients />;
}
