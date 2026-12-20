import { describe, expect, it } from "vitest";
import {
  computeDynamicGrowthFactor,
  computeDynamicHumidityCorrection,
} from "./humidity";

describe("dynamic κ-Köhler humidity correction", () => {
  it("increases smoothly with relative humidity without step jumps", () => {
    const gf30 = computeDynamicGrowthFactor(30);
    const gf50 = computeDynamicGrowthFactor(50);
    const gf75 = computeDynamicGrowthFactor(75);
    const gf85 = computeDynamicGrowthFactor(85);
    const gf95 = computeDynamicGrowthFactor(95);

    expect(gf30).toBe(1.06);
    expect(gf50).toBe(1.15);
    expect(gf75).toBe(1.45);
    expect(gf85).toBe(1.85);
    expect(gf95).toBe(3.85);
    expect(gf30).toBeLessThan(gf50);
    expect(gf50).toBeLessThan(gf75);
    expect(gf75).toBeLessThan(gf85);
    expect(gf85).toBeLessThan(gf95);
  });

  it("corrects pm1, pm25, and pm10 dynamically and flags high swelling when GF >= 1.45", () => {
    const moderate = computeDynamicHumidityCorrection({
      humidity: 50,
      pm1: 11.5,
      pm25: 23,
      pm10: 34.5,
      humidityAvailable: true,
      pmAvailable: true,
    });

    expect(moderate.active).toBe(true);
    expect(moderate.highSwelling).toBe(false);
    expect(moderate.pm1).toBe(10);
    expect(moderate.pm25).toBe(20);
    expect(moderate.pm10).toBe(30);

    const high = computeDynamicHumidityCorrection({
      humidity: 85,
      pm1: 18.5,
      pm25: 37,
      pm10: 55.5,
      humidityAvailable: true,
      pmAvailable: true,
    });

    expect(high.active).toBe(true);
    expect(high.highSwelling).toBe(true);
    expect(high.humidityCorrection?.warning).toBe(
      "High Humidity Aerosol Swelling",
    );
    expect(high.pm25).toBe(20);
  });
});
