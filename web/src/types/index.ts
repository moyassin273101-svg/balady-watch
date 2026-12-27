/**
 * Types taken from the API contract (../openapi.json). Regenerate api.d.ts with
 * `pnpm run gen:api` (and the Zod schemas with `pnpm run gen:zod`); never edit it by hand.
 */
import type { components } from "./api";

type Schemas = components["schemas"];

export type MeOut = Schemas["MeOut"];
export type GrantOut = Schemas["GrantOut"];
export type AuditEntryOut = Schemas["AuditEntryOut"];
export type Person = Schemas["Person"];
export type BranchOut = Schemas["BranchOut"];
export type BranchDetail = Schemas["BranchDetail"];
export type BranchCreate = Schemas["BranchCreate"];
export type BranchPatch = Schemas["BranchPatch"];
export type MasterImportPreview = Schemas["MasterImportPreview"];
export type MasterImportResult = Schemas["MasterImportResult"];
export type MasterImportRow = Schemas["MasterImportRow"];
export type MasterImportLicense = Schemas["MasterImportLicense"];
export type MasterImportCounts = Schemas["MasterImportCounts"];
export type RegionOut = Schemas["RegionOut"];
export type LicenseOut = Schemas["LicenseOut"];
export type AlertOut = Schemas["AlertOut"];
export type AssetItem = Schemas["AssetItem"];
export type DashboardSummary = Schemas["DashboardSummary"];
export type CaseItem = Schemas["CaseItem"];
export type CaseDetail = Schemas["CaseDetail"];
export type CaseDocument = Schemas["CaseDocument"];
export type CurrentStep = Schemas["CurrentStep"];
export type TaskOut = Schemas["TaskOut"];
export type MyTaskOut = Schemas["MyTaskOut"];
export type TaskLinkOut = Schemas["TaskLinkOut"];
export type DocumentOut = Schemas["DocumentOut"];
export type AgentStepOut = Schemas["AgentStepOut"];
export type AgentDecision = AgentStepOut["decision"];
/** DESIGN.md §2: the four step types. */
export type StepType = TaskOut["step_type"];
export type TaskState = TaskOut["state"];
export type CaseState = CaseItem["state"];
export type RobotRef = Schemas["RobotRef"];
export type RobotLaunch = Schemas["RobotLaunch"];
export type ConsoleConfig = Schemas["ConsoleConfig"];
export type ConsoleReservation = Schemas["ConsoleReservation"];
export type RobotRunStarted = Schemas["RobotRunStarted"];
export type RobotRunItem = Schemas["RobotRunItem"];
export type RobotRunDetail = Schemas["RobotRunDetail"];
export type RobotRunStepOut = Schemas["RobotRunStepOut"];
export type RobotRunStatus = RobotRunItem["status"];
export type RobotDiagnostics = Schemas["RobotDiagnostics"];
export type DiagnosticsAccount = Schemas["DiagnosticsAccount"];
export type DiagnosticsRobot = Schemas["DiagnosticsRobot"];
export type DiagnosticsConfig = Schemas["DiagnosticsConfig"];
export type RobotDefinitionOut = Schemas["RobotDefinitionOut"];
export type RobotDefinitionCreate = Schemas["RobotDefinitionCreate"];
export type RobotDefinitionPatch = Schemas["RobotDefinitionPatch"];
export type RobotStepOut = Schemas["RobotStepOut"];
export type PortalAccountItem = Schemas["PortalAccountItem"];
export type MasarBranchConfirm = Schemas["MasarBranchConfirm"];
export type MasarCandidate = Schemas["MasarCandidate"];
export type MasarReplyIn = Schemas["MasarReplyIn"];
export type MasarReplyOut = Schemas["MasarReplyOut"];
export type ClosureDecisionIn = Schemas["ClosureDecisionIn"];
export type RenewalVersionOut = Schemas["RenewalVersionOut"];
export type RobotClientOut = Schemas["RobotClientOut"];
export type RobotClientIssued = Schemas["RobotClientIssued"];
export type RobotClientCreate = Schemas["RobotClientCreate"];
/** Legacy queue (DESIGN.md §11, replaced by cases in P2). */
export type RenewalJobOut = Schemas["RenewalJobOut"];

export * from "./timeline";
export type AssetKindOut = Schemas["AssetKindOut"];
export type LicenseDraftOut = Schemas["LicenseDraftOut"];
export type DraftConfirm = Schemas["DraftConfirm"];
export type ConfirmResult = Schemas["ConfirmResult"];
export type SupersedePreview = Schemas["SupersedePreview"];
export type AssetStatusOut = Schemas["AssetStatusOut"];
export type StatusPreview = Schemas["StatusPreviewOut"];
export type PlannedStep = Schemas["PlannedStepOut"];
export type AssetDocument = Schemas["AssetDocument"];
export type CaseTriggerOut = Schemas["CaseTriggerOut"];
export type CaseTriggerPatch = Schemas["CaseTriggerPatch"];
export type TriggerTemplateOut = Schemas["TriggerTemplateOut"];
export type TriggerRobotOut = Schemas["TriggerRobotOut"];
export type ImportPreview = Schemas["ImportPreview"];
export type ImportRow = Schemas["ImportRow"];
export type ImportCounts = Schemas["ImportCounts"];
export type ImportResult = Schemas["ImportResult"];
/** License dashboard (P3): GET /dashboard/licenses and GET /dashboard/actions. */
export type LicenseDashboard = Schemas["LicenseDashboard"];
export type BandCounts = Schemas["BandCounts"];
export type CountsGroup = Schemas["CountsGroup"];
export type DashboardScope = Schemas["DashboardScope"];
export type DashboardCases = Schemas["CasesSummary"];
export type ActionPage = Schemas["ActionPage"];
export type ActionItem = Schemas["ActionItem"];
export type ActionReason = ActionItem["reason"];
export type BranchGroup = Schemas["BranchGroup"];
