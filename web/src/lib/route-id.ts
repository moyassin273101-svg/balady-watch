/** The largest id the API accepts (`DbId`: a positive 32-bit integer). */
export const MAX_DB_ID = 2_147_483_647;

/**
 * The id of a `[id]` route segment, or null when the API could never hold such an id:
 * the page then shows the Arabic not-found page instead of asking the API (which answers
 * 422). Digits only: `Number()` would also accept "1e3", "0x10", " 12 " and "1.0".
 */
export function parseRouteId(raw: string): number | null {
  if (!/^[1-9]\d{0,9}$/.test(raw)) return null;
  const id = Number(raw);
  return id <= MAX_DB_ID ? id : null;
}
