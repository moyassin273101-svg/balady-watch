type Translate = (key: string, defaultMessage?: string) => string;

/** «إنشاء ترخيص» for `asset.create`; the code itself for an action without a label. */
export function actionLabel(action: string, t: Translate): string {
  return t(`audit.actions.${action.replace(/\./g, "_")}`, action);
}

export function entityLabel(entity: string, t: Translate): string {
  return t(`audit.entities.${entity.replace(/\./g, "_")}`, entity);
}
