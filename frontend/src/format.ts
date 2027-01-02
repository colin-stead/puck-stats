/** Decimal minutes as m:ss, e.g. 21.47 → "21:28". */
export function formatMinutes(minutes: number) {
  const totalSecs = Math.round(minutes * 60);
  return `${Math.floor(totalSecs / 60)}:${String(totalSecs % 60).padStart(2, '0')}`;
}
