import type * as z from "zod";

import * as gen from "@/schemas/generated/zod.gen";

/**
 * The API routes the web calls, with the Zod schema of each answer and of each JSON body
 * (generated from ../openapi.json: `pnpm run gen:zod`). lib/api.ts refuses an answer that
 * does not match and a route that is not listed here, so no screen renders unchecked data.
 *
 * A new endpoint: regenerate, then add its line. `response: null` = the answer has no body
 * the web reads. Unknown extra fields are accepted (and dropped); a missing or wrongly
 * typed field is refused.
 */
interface Route {
  response: z.ZodType | null;
  body?: z.ZodType;
}

export const ROUTES: Record<string, Route> = {
  "GET /me": { response: gen.zMeMeGetResponse },
  "GET /me/tasks": { response: gen.zGetMyTasksMeTasksGetResponse },
  "GET /assets": { response: gen.zGetAssetsAssetsGetResponse },
  "GET /branches": { response: gen.zListBranchesBranchesGetResponse },
  "GET /branches/details": { response: gen.zListBranchDetailsBranchesDetailsGetResponse },
  "GET /branches/{branch_id}": { response: gen.zGetBranchBranchesBranchIdGetResponse },
  "POST /branches": { response: gen.zCreateBranchBranchesPostResponse, body: gen.zCreateBranchBranchesPostBody },
  "PATCH /branches/{branch_id}": { response: gen.zUpdateBranchBranchesBranchIdPatchResponse, body: gen.zUpdateBranchBranchesBranchIdPatchBody },
  "GET /regions": { response: gen.zListRegionsRegionsGetResponse },
  "GET /dashboard/summary": { response: gen.zGetDashboardSummaryDashboardSummaryGetResponse },
  "GET /dashboard/licenses": { response: gen.zGetLicenseDashboardDashboardLicensesGetResponse },
  "GET /dashboard/actions": { response: gen.zGetDashboardActionsDashboardActionsGetResponse },
  "GET /cases": { response: gen.zGetCasesCasesGetResponse },
  "GET /cases/{case_id}": { response: gen.zGetCaseDetailCasesCaseIdGetResponse },
  "GET /cases/{case_id}/agent-steps": { response: gen.zGetCaseAgentStepsCasesCaseIdAgentStepsGetResponse },
  "GET /cases/{case_id}/robot-runs": { response: gen.zGetCaseRobotRunsCasesCaseIdRobotRunsGetResponse },
  "POST /documents": { response: gen.zUploadDocumentDocumentsPostResponse },
  "POST /tasks/{task_id}/complete": { response: gen.zCompleteTaskTasksTaskIdCompletePostResponse, body: gen.zTaskComplete },
  "POST /tasks/{task_id}/decide": { response: gen.zDecideTaskTasksTaskIdDecidePostResponse, body: gen.zTaskDecide },
  "POST /tasks/{task_id}/robot-run": { response: gen.zStartRobotRunTasksTaskIdRobotRunPostResponse },
  "POST /tasks/{task_id}/masar-branch": {
    response: gen.zConfirmMasarBranchTasksTaskIdMasarBranchPostResponse,
    body: gen.zMasarBranchConfirm,
  },
  // Renewal v4 (docs/features/renewal-v4.md): the manual Masar reply and the closure decision.
  "POST /tasks/{task_id}/masar-reply": {
    response: gen.zRecordMasarReplyTasksTaskIdMasarReplyPostResponse,
    body: gen.zRecordMasarReplyTasksTaskIdMasarReplyPostBody,
  },
  "POST /tasks/{task_id}/closure-decision": {
    response: gen.zTakeClosureDecisionTasksTaskIdClosureDecisionPostResponse,
    body: gen.zTakeClosureDecisionTasksTaskIdClosureDecisionPostBody,
  },
  "POST /task-links/resolve": { response: gen.zResolveTaskLinkTaskLinksResolvePostResponse, body: gen.zTaskLinkResolve },
  "POST /robot-runs/{run_id}/launch": { response: gen.zLaunchRobotRunRobotRunsRunIdLaunchPostResponse },
  "POST /robot-runs/{run_id}/cancel": { response: null },
  "POST /robot-runs/{run_id}/heartbeat": { response: null },
  "GET /robots/diagnostics": { response: gen.zGetRobotDiagnosticsRobotsDiagnosticsGetResponse },
  // The robot PC's console (docs/features/robot-console.md). The stream is lib/robot-console-api.ts.
  "GET /rpa/console/config": { response: gen.zGetConfigRpaConsoleConfigGetResponse },
  "POST /rpa/console/runs/{run_id}/reserve": { response: gen.zReserveRpaConsoleRunsRunIdReservePostResponse },
  "POST /rpa/console/heartbeat": {
    response: gen.zHeartbeatRpaConsoleHeartbeatPostResponse,
    body: gen.zHeartbeatRpaConsoleHeartbeatPostBody,
  },
  "GET /admin/robot-definitions": { response: gen.zListRobotDefinitionsAdminRobotDefinitionsGetResponse },
  "POST /admin/robot-definitions": {
    response: gen.zCreateRobotDefinitionAdminRobotDefinitionsPostResponse,
    body: gen.zRobotDefinitionCreate,
  },
  "PATCH /admin/robot-definitions/{key}": {
    response: gen.zUpdateRobotDefinitionAdminRobotDefinitionsKeyPatchResponse,
    body: gen.zRobotDefinitionPatch,
  },
  "GET /admin/robot-steps": { response: gen.zListRobotStepsAdminRobotStepsGetResponse },
  "GET /admin/portal-accounts": { response: gen.zListPortalAccountsAdminPortalAccountsGetResponse },
  // Robot clients (docs/features/robot-clients.md). Create and rotate answer with the token once.
  "GET /admin/robot-clients": { response: gen.zListRobotClientsAdminRobotClientsGetResponse },
  "POST /admin/robot-clients": {
    response: gen.zCreateRobotClientAdminRobotClientsPostResponse,
    body: gen.zCreateRobotClientAdminRobotClientsPostBody,
  },
  "POST /admin/robot-clients/{key}/rotate": {
    response: gen.zRotateRobotClientAdminRobotClientsKeyRotatePostResponse,
    body: gen.zRotateRobotClientAdminRobotClientsKeyRotatePostBody,
  },
  "POST /admin/robot-clients/{key}/revoke": { response: gen.zRevokeRobotClientAdminRobotClientsKeyRevokePostResponse },
  // Case triggers (docs/features/case-triggers.md).
  "GET /admin/case-triggers": { response: gen.zListCaseTriggersAdminCaseTriggersGetResponse },
  "PATCH /admin/case-triggers/{trigger_id}": {
    response: gen.zUpdateCaseTriggerAdminCaseTriggersTriggerIdPatchResponse,
    body: gen.zCaseTriggerPatch,
  },
  // Renewal versions (docs/features/renewal-v4.md).
  "GET /admin/renewal-versions": { response: gen.zListVersionsAdminRenewalVersionsGetResponse },
  "PUT /admin/renewal-versions/{template_kind}": {
    response: gen.zSetVersionAdminRenewalVersionsTemplateKindPutResponse,
    body: gen.zSetVersionAdminRenewalVersionsTemplateKindPutBody,
  },
  // License intake (docs/features/license-intake.md). Multipart routes have no JSON body.
  "GET /asset-kinds": { response: gen.zGetAssetKindsAssetKindsGetResponse },
  "POST /licenses/extract": { response: gen.zExtractLicenseLicensesExtractPostResponse },
  "GET /licenses/drafts/{draft_id}": { response: gen.zGetLicenseDraftLicensesDraftsDraftIdGetResponse },
  "POST /licenses/drafts/{draft_id}/confirm": {
    response: gen.zConfirmLicenseDraftLicensesDraftsDraftIdConfirmPostResponse,
    body: gen.zDraftConfirm,
  },
  "POST /assets/{asset_id}/status": { response: gen.zSetAssetStatusAssetsAssetIdStatusPostResponse, body: gen.zAssetStatusChange },
  "GET /assets/{asset_id}/status-preview": { response: gen.zPreviewAssetStatusAssetsAssetIdStatusPreviewGetResponse },
  "GET /assets/{asset_id}/documents": { response: gen.zGetAssetDocumentsAssetsAssetIdDocumentsGetResponse },
  "GET /imports/licenses/template": { response: null },
  "POST /imports/licenses": { response: gen.zPreviewLicenseImportImportsLicensesPostResponse },
  "GET /imports/{import_id}": { response: gen.zGetLicenseImportImportsImportIdGetResponse },
  "POST /imports/{import_id}/commit": { response: gen.zCommitLicenseImportImportsImportIdCommitPostResponse },
  "GET /imports/master/template": { response: null },
  "POST /imports/master": { response: gen.zPreviewMasterImportImportsMasterPostResponse },
  "POST /imports/master/{import_id}/commit": { response: gen.zCommitMasterImportImportsMasterImportIdCommitPostResponse },
  // No screen yet (P4): listed so the audit log and the user forms start out checked.
  "GET /admin/audit-log": { response: gen.zListAuditLogAdminAuditLogGetResponse },
  "GET /admin/users": { response: gen.zListUsersAdminUsersGetResponse },
  "POST /admin/users": { response: gen.zCreateUserAdminUsersPostResponse, body: gen.zUserCreate },
  "GET /admin/roles": { response: gen.zListRolesAdminRolesGetResponse },
  "POST /admin/users/{user_id}/roles": { response: gen.zGrantRoleAdminUsersUserIdRolesPostResponse, body: gen.zGrantCreate },
};

const compiled = Object.entries(ROUTES).map(([name, route]) => {
  const [method, template] = name.split(" ");
  const pattern = template.replace(/\{[^}]+\}/g, "[^/]+");
  return { name, method, test: new RegExp(`^${pattern}$`), route };
});

/** The route of a request ("GET /cases/{case_id}"), or null when the web does not know it. */
export function findRoute(method: string, path: string): { name: string; route: Route } | null {
  const bare = path.split(/[?#]/)[0];
  const verb = method.toUpperCase();
  return compiled.find((entry) => entry.method === verb && entry.test.test(bare)) ?? null;
}
