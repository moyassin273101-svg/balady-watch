import { useCallback, useState } from "react";
import { useTranslate } from "@refinedev/core";

import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";
import { useRobotDefinitions } from "./use-robot-definitions";
import { useRobotJsProcesses } from "./use-robot-js-processes";
import type { RobotDefinitionOut } from "@/types";

/** Replace the saved definition in place (edit) or append it (create). */
function mergeSaved(current: RobotDefinitionOut[], saved: RobotDefinitionOut): RobotDefinitionOut[] {
  const idx = current.findIndex((d) => d.key === saved.key);
  if (idx < 0) return [...current, saved];
  const next = [...current];
  next[idx] = saved;
  return next;
}

export function useRobotsManagePage() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const canManage = can(user?.permissions, "robots", "manage");
  const { definitions, steps, loading, error, reload, setDefinitions } = useRobotDefinitions(
    canManage,
    t("robot.manage.error.loadFailed"),
  );
  const { processNames, robotJsAvailable } = useRobotJsProcesses(canManage);
  const [showForm, setShowForm] = useState(false);
  const [editingKey, setEditingKey] = useState<string | null>(null);

  const startCreate = useCallback((): void => {
    setEditingKey(null);
    setShowForm(true);
  }, []);

  const startEdit = useCallback((key: string): void => {
    setEditingKey(key);
    setShowForm(true);
  }, []);

  const closeForm = useCallback((): void => {
    setShowForm(false);
    setEditingKey(null);
  }, []);

  const onSave = useCallback(
    (saved: RobotDefinitionOut): void => {
      setDefinitions((current) => mergeSaved(current, saved));
      reload();
      closeForm();
    },
    [setDefinitions, reload, closeForm],
  );

  const editing = editingKey === null ? undefined : definitions.find((d) => d.key === editingKey);

  return {
    t,
    status,
    canManage,
    definitions,
    steps,
    loading,
    error,
    processNames,
    robotJsAvailable,
    showForm,
    editingKey,
    editing,
    startCreate,
    startEdit,
    onSave,
    onCancel: closeForm,
    reload,
  };
}
