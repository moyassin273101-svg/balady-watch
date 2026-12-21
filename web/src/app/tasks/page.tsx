import { pageMetadata } from "@/lib/page-titles";

import { TaskInbox } from "./task-inbox";

export const metadata = pageMetadata("/tasks");

export default function TasksPage() {
  return <TaskInbox />;
}
