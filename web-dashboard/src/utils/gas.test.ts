import { describe, expect, it } from "vitest";
import { vocIndexToWellUgM3 } from "./gas";

describe("vocIndexToWellUgM3", () => {
  it("maps the clean-air baseline (VOC Index 100) near 245 µg/m³ under WELL", () => {
    expect(vocIndexToWellUgM3(100)).toBeCloseTo(245.28, 1);
  });

  it("increases monotonically and clamps invalid or out-of-range inputs", () => {
    const low = vocIndexToWellUgM3(1);
    const mid = vocIndexToWellUgM3(200);
    const high = vocIndexToWellUgM3(500);
    expect(low).toBeGreaterThan(0);
    expect(mid).toBeGreaterThan(low);
    expect(high).toBeGreaterThan(mid);
    expect(vocIndexToWellUgM3(999)).toBe(high);
    expect(vocIndexToWellUgM3(-5)).toBe(low);
    expect(vocIndexToWellUgM3(Number.NaN)).toBe(0);
  });
});
