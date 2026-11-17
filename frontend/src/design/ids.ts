/**
 * Truncate a stable id for display while keeping its type prefix and tail,
 * e.g. `exe_01HZX3K9Q2VWXYZ` -> `exe_01HZX3…WXYZ`. Ids no longer than
 * `max` are returned unchanged. The full value must still reach assistive
 * technology and the clipboard (see `IdChip`).
 */
export function truncateId(value: string, max = 16): string {
  if (max < 8 || value.length <= max) return value;
  const tail = 4;
  const head = max - tail - 1;
  return `${value.slice(0, head)}…${value.slice(-tail)}`;
}
