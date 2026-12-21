"use client";

import { useTranslate } from "@refinedev/core";

import type { RobotStepOut } from "@/types";
import type { FormErrors, RobotFormState, RobotTextField } from "@/lib/robot-form";

interface RobotDefinitionFormFieldsProps {
  form: RobotFormState;
  isEdit: boolean;
  processNames: string[];
  robotJsAvailable: boolean | null;
  steps: RobotStepOut[];
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
  onToggleIsActive: () => void;
}

export function RobotDefinitionFormFields({
  form,
  isEdit,
  processNames,
  robotJsAvailable,
  steps,
  errors,
  onChange,
  onToggleIsActive,
}: RobotDefinitionFormFieldsProps) {
  return (
    <>
      <KeyField form={form} errors={errors} onChange={onChange} isEdit={isEdit} />
      <DisplayNameField form={form} errors={errors} onChange={onChange} />
      <ProcessField
        form={form}
        errors={errors}
        onChange={onChange}
        processNames={processNames}
        robotJsAvailable={robotJsAvailable}
      />
      <StepField form={form} errors={errors} onChange={onChange} steps={steps} isEdit={isEdit} />
      <ActionField form={form} errors={errors} onChange={onChange} isEdit={isEdit} />
      <AccountField form={form} errors={errors} onChange={onChange} isEdit={isEdit} />
      {isEdit && <IsActiveField form={form} onToggle={onToggleIsActive} />}
    </>
  );
}

function KeyField({
  form,
  errors,
  onChange,
  isEdit,
}: {
  form: { key: string };
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
  isEdit: boolean;
}) {
  const t = useTranslate();
  return (
    <div>
      <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.key")}</label>
      <input
        type="text"
        value={form.key}
        onChange={(e) => onChange("key", e.target.value)}
        placeholder={t("robot.manage.form.keyHint")}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
        disabled={isEdit}
      />
      {errors.key && <p className="mt-1 text-xs text-danger-ink">{errors.key}</p>}
    </div>
  );
}

function DisplayNameField({
  form,
  errors,
  onChange,
}: {
  form: { display_name_ar: string };
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
}) {
  const t = useTranslate();
  return (
    <div>
      <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.displayNameAr")}</label>
      <input
        type="text"
        value={form.display_name_ar}
        onChange={(e) => onChange("display_name_ar", e.target.value)}
        placeholder={t("robot.manage.form.displayNameHint")}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      />
      {errors.display_name_ar && (
        <p className="mt-1 text-xs text-danger-ink">{errors.display_name_ar}</p>
      )}
    </div>
  );
}

function ProcessField({
  form,
  errors,
  onChange,
  processNames,
  robotJsAvailable,
}: {
  form: { process_name: string };
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
  processNames: string[];
  robotJsAvailable: boolean | null;
}) {
  const t = useTranslate();
  if (robotJsAvailable === false) {
    return (
      <div>
        <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.processLabel")}</label>
        <input
          type="text"
          value={form.process_name}
          onChange={(e) => onChange("process_name", e.target.value)}
          placeholder={t("robot.manage.form.processInput")}
          className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
        />
        <p className="mt-1 text-xs text-warning-ink">{t("robot.manage.form.robotJsUnavailable")}</p>
        <p className="mt-0.5 text-xs text-muted" dir="ltr">{t("robot.manage.form.processHint")}</p>
        {errors.process_name && <p className="mt-1 text-xs text-danger-ink">{errors.process_name}</p>}
      </div>
    );
  }
  return (
    <div>
      <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.processLabel")}</label>
      <select
        value={form.process_name}
        onChange={(e) => onChange("process_name", e.target.value)}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="">{t("robot.manage.form.processFromRobotJs")}</option>
        {form.process_name && !processNames.includes(form.process_name) && (
          <option value={form.process_name}>{form.process_name}</option>
        )}
        {processNames.map((name) => (
          <option key={name} value={name}>{name}</option>
        ))}
      </select>
      {errors.process_name && <p className="mt-1 text-xs text-danger-ink">{errors.process_name}</p>}
    </div>
  );
}

function StepField({
  form,
  errors,
  onChange,
  steps,
  isEdit,
}: {
  form: { step_key: string };
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
  steps: RobotStepOut[];
  isEdit: boolean;
}) {
  const t = useTranslate();
  return (
    <div>
      <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.stepKey")}</label>
      <select
        value={form.step_key}
        onChange={(e) => onChange("step_key", e.target.value)}
        disabled={isEdit}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="">{t("robot.manage.form.stepHint")}</option>
        {steps.map((s) => (
          <option key={s.step_key} value={s.step_key}>
            {s.step_name_ar} ({s.step_key})
          </option>
        ))}
      </select>
      {errors.step_key && <p className="mt-1 text-xs text-danger-ink">{errors.step_key}</p>}
    </div>
  );
}

function ActionField({
  form,
  errors,
  onChange,
  isEdit,
}: {
  form: { action: string };
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
  isEdit: boolean;
}) {
  const t = useTranslate();
  return (
    <div>
      <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.action")}</label>
      <select
        value={form.action}
        onChange={(e) => onChange("action", e.target.value)}
        disabled={isEdit}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="">{t("robot.manage.form.actionHint")}</option>
        <option value="submit_renewal">{t("actions.submit_renewal")}</option>
        <option value="check_status">{t("actions.check_status")}</option>
        <option value="verify_payment">{t("actions.verify_payment")}</option>
        <option value="download_license">{t("actions.download_license")}</option>
        <option value="lift_suspension">{t("actions.lift_suspension")}</option>
        <option value="reissue_license">{t("actions.reissue_license")}</option>
      </select>
      {errors.action && <p className="mt-1 text-xs text-danger-ink">{errors.action}</p>}
    </div>
  );
}

function AccountField({
  form,
  errors,
  onChange,
  isEdit,
}: {
  form: { account_key: string };
  errors: FormErrors;
  onChange: (field: RobotTextField, value: string) => void;
  isEdit: boolean;
}) {
  const t = useTranslate();
  return (
    <div>
      <label className="block text-xs font-medium text-muted mb-1">{t("robot.manage.form.accountKey")}</label>
      <input
        type="text"
        value={form.account_key}
        onChange={(e) => onChange("account_key", e.target.value)}
        disabled={isEdit}
        placeholder={t("robot.manage.form.accountHint")}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      />
      {!isEdit && <p className="mt-1 text-xs text-muted">{t("robot.manage.form.accountRegistered")}</p>}
      {errors.account_key && <p className="mt-1 text-xs text-danger-ink">{errors.account_key}</p>}
    </div>
  );
}

function IsActiveField({
  form,
  onToggle,
}: {
  form: { is_active: boolean };
  onToggle: () => void;
}) {
  const t = useTranslate();
  return (
    <div className="flex items-center gap-3">
      <input
        id="is_active"
        type="checkbox"
        checked={form.is_active}
        onChange={onToggle}
        className="rounded border-line bg-surface text-brand focus:ring-0"
      />
      <label htmlFor="is_active" className="text-sm font-medium text-ink">
        {form.is_active ? t("robot.manage.active") : t("robot.manage.inactive")}
      </label>
    </div>
  );
}
