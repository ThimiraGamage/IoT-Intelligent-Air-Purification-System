import type { HumidityCorrection } from "../types";

const KAPPA_MIXED_AEROSOL = 0.15;

/**
 * Continuous κ-Köhler hygroscopic growth factor:
 * GF(RH) = 1 + κ · (aw / (1 - aw)), where aw = clamp(RH, 0, 98) / 100.
 * Scales smoothly with humidity instead of jumping at a fixed RH threshold.
 */
export function computeDynamicGrowthFactor(humidityPercent: number): number {
  if (!Number.isFinite(humidityPercent) || humidityPercent <= 0) {
    return 1;
  }
  const aw = Math.min(Math.max(humidityPercent, 0), 98) / 100;
  const gf = 1 + KAPPA_MIXED_AEROSOL * (aw / (1 - aw));
  return Number(gf.toFixed(2));
}

export function computeDynamicHumidityCorrection(params: {
  humidity: number;
  pm1: number;
  pm25: number;
  pm10: number;
  humidityAvailable: boolean;
  pmAvailable: boolean;
  override?: {
    active?: boolean;
    growthFactor?: number;
    correctedPm25?: number | null;
    correctedPm10?: number | null;
    warning?: string;
  };
}): {
  active: boolean;
  highSwelling: boolean;
  pm1: number;
  pm25: number;
  pm10: number;
  humidityCorrection: HumidityCorrection | null;
} {
  const {
    humidity,
    pm1: rawPm1,
    pm25: rawPm25,
    pm10: rawPm10,
    humidityAvailable,
    pmAvailable,
    override,
  } = params;

  if (!humidityAvailable || !pmAvailable) {
    return {
      active: false,
      highSwelling: false,
      pm1: rawPm1,
      pm25: rawPm25,
      pm10: rawPm10,
      humidityCorrection: null,
    };
  }

  const growthFactor =
    typeof override?.growthFactor === "number" && override.growthFactor >= 1
      ? Number(override.growthFactor.toFixed(2))
      : computeDynamicGrowthFactor(humidity);

  const active = growthFactor > 1.01 || Boolean(override?.active);
  if (!active) {
    return {
      active: false,
      highSwelling: false,
      pm1: rawPm1,
      pm25: rawPm25,
      pm10: rawPm10,
      humidityCorrection: null,
    };
  }

  const pm1 = Number((rawPm1 / growthFactor).toFixed(2));
  const pm25 =
    typeof override?.correctedPm25 === "number"
      ? Number(override.correctedPm25.toFixed(2))
      : Number((rawPm25 / growthFactor).toFixed(2));
  const pm10 =
    typeof override?.correctedPm10 === "number"
      ? Number(override.correctedPm10.toFixed(2))
      : Number((rawPm10 / growthFactor).toFixed(2));
  const highSwelling = growthFactor >= 1.45 || Boolean(override?.warning);

  return {
    active: true,
    highSwelling,
    pm1,
    pm25,
    pm10,
    humidityCorrection: {
      active: true,
      highSwelling,
      growthFactor,
      correctedPm25: pm25,
      correctedPm10: pm10,
      warning: highSwelling
        ? override?.warning || "High Humidity Aerosol Swelling"
        : undefined,
    },
  };
}
