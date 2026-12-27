import { RobotConsoleView } from "@/components/robot-console/robot-console-view";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/robot-console");

export const instant = false;

export default function RobotConsolePage() {
  return <RobotConsoleView />;
}
