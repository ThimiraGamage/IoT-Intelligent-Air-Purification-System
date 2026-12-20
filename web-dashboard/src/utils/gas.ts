/**
 * Convert Sensirion SGP41 VOC Index (1..500, baseline 100) into an approximate
 * WELL Building Standard TVOC mass concentration (µg/m³, Mølhave equivalent).
 *
 * Formula from Sensirion Application Note ("Compliance of Sensirion's VOC
 * Sensors with Building Standards"):
 *   TVOC_WELL [µg/m³] = (ln(501 - VOCIndex) - 6.24) * (-996.94)
 */
export function vocIndexToWellUgM3(vocIndex: number): number {
  if (!Number.isFinite(vocIndex)) return 0;
  const clamped = Math.min(500, Math.max(1, vocIndex));
  const raw = (Math.log(501 - clamped) - 6.24) * -996.94;
  return Math.max(0, Math.round(raw * 100) / 100);
}
