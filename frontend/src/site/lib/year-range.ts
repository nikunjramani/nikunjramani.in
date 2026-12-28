/**
 * "2018–2022", or "2022–present" while there is no end year. The API leaves an empty end year
 * out of its response, so missing and null both mean ongoing.
 */
export function yearRange(start?: number | null, end?: number | null): string | null {
  if (!start) return end ? `${end}` : null;
  return `${start}–${end ?? "present"}`;
}
