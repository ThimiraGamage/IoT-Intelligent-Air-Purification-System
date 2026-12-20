import type { AutomationRule, Device, HistoryPoint } from "../types";

export function shouldRunRule(
  rule: AutomationRule,
  device: Device,
  latest: HistoryPoint,
  now: Date,
): boolean {
  if (!rule.enabled || !device.online) return false;
  if (rule.sensor === "time")
    return (
      rule.time ===
      `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`
    );
  if (rule.sensor === "filter") return device.filterLife <= rule.threshold;
  return latest[rule.sensor] > rule.threshold;
}

export function validateCommand(
  device: Device,
  patch: Partial<Device>,
): string | null {
  if (!device.online)
    return "Device is offline. Reconnect before sending a command.";
  if (device.childLock && Object.keys(patch).some((key) => key !== "childLock"))
    return "Child lock is enabled. Unlock the controls first.";
  if (patch.uv && (!device.interlockClosed || !(patch.power ?? device.power)))
    return "UV-C request rejected: power must be on and the hardware safety interlock closed.";
  if (
    patch.fanSpeed !== undefined &&
    (!Number.isInteger(patch.fanSpeed) ||
      patch.fanSpeed < 1 ||
      patch.fanSpeed > 5)
  )
    return "Choose a fan speed from 1 to 5.";
  if (
    patch.fanPercent !== undefined &&
    (!Number.isFinite(patch.fanPercent) ||
      patch.fanPercent < 0 ||
      patch.fanPercent > 100)
  )
    return "Fan speed percentage must be between 0 and 100%.";
  if (
    patch.brightness !== undefined &&
    (!Number.isFinite(patch.brightness) ||
      patch.brightness < 0 ||
      patch.brightness > 100)
  )
    return "Display brightness must be between 0 and 100%.";
  if (
    patch.mode !== undefined &&
    !["auto", "manual", "sleep", "turbo", "eco"].includes(patch.mode)
  )
    return "Unknown purification mode.";
  if (patch.interlockClosed !== undefined)
    return "Hardware safety interlocks cannot be changed by device commands.";
  return null;
}

export function fanPercentToStage(pct: number): number {
  if (pct <= 28) return 1;
  if (pct <= 48) return 2;
  if (pct <= 68) return 3;
  if (pct <= 88) return 4;
  return 5;
}

export function fanStageToPercent(stage: number): number {
  const map = [0, 25, 45, 65, 85, 100];
  return map[Math.max(0, Math.min(5, Math.round(stage)))] ?? 45;
}

export function confirmedDeviceState(
  device: Device,
  patch: Partial<Device>,
): Device {
  const next = { ...device };
  const allowed = [
    "power",
    "mode",
    "fanSpeed",
    "fanPercent",
    "uv",
    "aroma",
    "childLock",
    "brightness",
  ] as const;
  for (const key of allowed)
    if (patch[key] !== undefined) Object.assign(next, { [key]: patch[key] });
  if (patch.fanPercent !== undefined) {
    const clamped = Math.max(0, Math.min(100, Math.round(patch.fanPercent)));
    next.fanPercent = clamped;
    next.fanSpeed = fanPercentToStage(clamped);
  } else if (patch.fanSpeed !== undefined) {
    next.fanPercent = fanStageToPercent(patch.fanSpeed);
  }
  if (patch.mode === "sleep") {
    next.fanSpeed = 1;
    next.fanPercent = 25;
    next.brightness = 20;
  }
  if (patch.mode === "eco") {
    next.fanSpeed = 1;
    next.fanPercent = 30;
  }
  if (patch.mode === "turbo") {
    next.fanSpeed = 5;
    next.fanPercent = 100;
  }
  if (patch.mode === "auto") {
    next.fanSpeed = 2;
    next.fanPercent = next.fanPercent ?? 45;
  }
  if (!next.power || !next.interlockClosed) next.uv = false;
  if (!next.power) next.aroma = false;
  return next;
}
