import { useCallback, useState } from "react";
import { useTranslate } from "@refinedev/core";

import { useAuth } from "@/providers/auth-provider";
import { useRobotDefinitions } from "./use-robot-definitions";
import { useRobotJsProcesses } from "./use-robot-js-processes";
import type { RobotDefinitionOut } from "@/types";

export function useRobotsManagePage() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const { definitions: remoteDefinitions, steps, loading, error } = useRobotDefinitions();
  const { processNames, robotJsAvailable } = useRobotJsProcesses();
  const [localAdditions, setLocalAdditions] = useState<RobotDefinitionOut[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [editingKey, setEditingKey] = useState<string | null>(null);

  const definitions = [...remoteDefinitions, ...localAdditions];

  const canManage = user?.permissions.includes("robots:manage") ?? false;

  const onSave = useCallback(
    (saved: RobotDefinitionOut) => {
      setLocalAdditions((current) => {
        const idx = current.findIndex((d) => d.key === saved.key);
        if (idx >= 0) {
          const next = [...current];
          next[idx] = saved;
          return next;
        }
        return [...current, saved];
      });
      setShowForm(false);
      setEditingKey(null);
    },
    [],
  );

  const onCancel = useCallback(() => {
    setShowForm(false);
    setEditingKey(null);
  }, []);

  const editing = definitions.find((d) => d.key === editingKey);

  return {
    t,
    status,
    user,
    definitions,
    steps,
    loading,
    error,
    processNames,
    robotJsAvailable,
    showForm,
    setShowForm,
    editingKey,
    setEditingKey,
    canManage,
    onSave,
    onCancel,
    editing,
  };
}
