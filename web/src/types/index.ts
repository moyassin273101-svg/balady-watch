/**
 * Types taken from the API contract (../openapi.json). Regenerate api.d.ts with
 * `npm run gen:api`; never edit it by hand.
 */
import type { components } from "./api";

type Schemas = components["schemas"];

export type BranchOut = Schemas["BranchOut"];
export type LicenseOut = Schemas["LicenseOut"];
export type AlertOut = Schemas["AlertOut"];
/** Legacy queue (DESIGN.md §11, replaced by cases in P2). */
export type RenewalJobOut = Schemas["RenewalJobOut"];

export * from "./provisional";
export * from "./timeline";
