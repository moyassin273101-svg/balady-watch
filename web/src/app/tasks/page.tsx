import { TaskInbox } from "./task-inbox";
import { pageMetadata } from "@/lib/page-titles";

export const metadata = pageMetadata("/tasks");

export default function TasksPage() {
  return <TaskInbox />;
}
