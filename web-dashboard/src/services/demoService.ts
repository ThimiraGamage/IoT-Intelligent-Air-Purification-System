import type {
  AppActions,
  AppNotification,
  AppState,
  AutomationRule,
  Device,
  DeviceCommand,
  HistoryPoint,
  SensorKey,
  Settings,
} from "../types";
import { calculateAqi } from "../utils/aqi";
import { vocIndexToWellUgM3 } from "../utils/gas";
import { computeDynamicHumidityCorrection } from "../utils/humidity";

interface LiveTelemetryPayload {
  updatedAt?: string;
  uptimeMs?: number;
  calibrating?: boolean;
  calibrationRemainingSec?: number;
  sgp41Conditioning?: boolean;
  control?: {
    power?: boolean;
    mode?: Device["mode"];
    fanSpeed?: number;
    fanPercent?: number;
    uv?: boolean;
    aroma?: boolean;
    childLock?: boolean;
    brightness?: number;
    stage?: string;
    updatedAt?: string;
  };
  sensors?: Partial<
    Record<
      | SensorKey
      | "typicalParticleSize"
      | "vocIndex"
      | "noxIndex"
      | "tvocUgM3"
      | "srawVoc"
      | "srawNox",
      number | null
    >
  >;
  available?: Partial<Record<SensorKey, boolean>>;
  humidityCorrection?: {
    active?: boolean;
    growthFactor?: number;
    correctedPm25?: number | null;
    correctedPm10?: number | null;
    warning?: string;
  };
}
import {
  isFirebaseConfigured,
  registerUserDeviceInRtdb,
  removeDeviceInRtdb,
  saveUserProfileInRtdb,
  saveUserSettingsInRtdb,
  subscribeAuthState,
  subscribeDeviceShareMembershipInRtdb,
  subscribeRtdbValue,
  subscribeUserDevicesInRtdb,
  subscribeUserSettingsInRtdb,
  updateRtdbValues,
} from "./firebase";
import {
  createHistory,
  initialDevices,
  initialNotifications,
  initialRules,
  initialSettings,
  makeLivePoint,
  readingsFromHistory,
} from "../mock/data";
import {
  confirmedDeviceState,
  fanStageToPercent,
  shouldRunRule,
  validateCommand,
} from "./automation";
import {
  browserStorage,
  loadSavedState,
  saveState,
  type StorageLike,
} from "./storage";
import type { AirService } from "./api";

const id = () =>
  globalThis.crypto?.randomUUID?.() ??
  `demo-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const VALID_MODES = ["auto", "manual", "sleep", "turbo", "eco"];
const validDevice = (device: Device) =>
  typeof device?.id === "string" &&
  typeof device.name === "string" &&
  typeof device.room === "string" &&
  typeof device.online === "boolean" &&
  typeof device.power === "boolean" &&
  VALID_MODES.includes(device.mode) &&
  Number.isFinite(device.fanSpeed) &&
  Number.isFinite(device.filterLife) &&
  Number.isFinite(device.operatingHours);
const validRule = (rule: AutomationRule) =>
  typeof rule?.id === "string" &&
  typeof rule.name === "string" &&
  ["pm25", "aqi", "time", "filter"].includes(rule.sensor) &&
  ["turbo", "sleep", "notify"].includes(rule.action) &&
  Number.isFinite(rule.threshold) &&
  typeof rule.enabled === "boolean" &&
  /^([01]\d|2[0-3]):[0-5]\d$/.test(rule.time);
const validNotification = (item: AppNotification) =>
  typeof item?.id === "string" &&
  typeof item.title === "string" &&
  typeof item.message === "string" &&
  typeof item.category === "string" &&
  typeof item.read === "boolean" &&
  Number.isFinite(Date.parse(item.timestamp)) &&
  ["info", "warning", "critical", "success"].includes(item.severity);

/** Browser-local simulator. A pending command is acknowledged only by this mock,
 * never by physical hardware. UI state cannot override a hardware interlock. */
export class DemoAirService implements AirService, AppActions {
  private state: AppState;
  private histories = new Map<string, HistoryPoint[]>();
  private listeners = new Set<() => void>();
  private interval?: ReturnType<typeof setInterval>;
  private commandTimers = new Set<ReturnType<typeof setTimeout>>();
  private deviceCommands = new Map<string, DeviceCommand>();
  private recoveringDevices = new Set<string>();
  private toastTimer?: ReturnType<typeof setTimeout>;
  private cooldown = new Map<string, number>();
  private ticks = 0;
  private deletedIds: string[] = [];
  private readonly storage: StorageLike | undefined;
  private liveDevices = new Set<string>();
  private lastLiveAt = new Map<string, number>();
  private lastLiveSignature = new Map<string, string>();
  private lastRawPayloads = new Map<string, LiveTelemetryPayload>();
  private liveCalibrating = new Map<string, number | null>();
  private liveAvailability = new Map<string, Partial<Record<SensorKey, boolean>>>();
  private rtdbUnsubs = new Map<string, () => void>();
  private shareGuardUnsubs = new Map<string, () => void>();
  private lastControlSentAt = new Map<string, number>();
  private autoBoostedDevices = new Set<string>();
  private suppressAutoBoostReset = false;
  private currentUid: string | null = null;
  private currentUserEmail: string | null = null;
  private userDevicesUnsub?: () => void;
  private userSettingsUnsub?: () => void;
  private readonly liveCloudMode: boolean;

  constructor(
    storage: StorageLike | undefined = browserStorage(),
    options?: { liveCloudMode?: boolean },
  ) {
    this.storage = storage;
    this.liveCloudMode =
      options?.liveCloudMode ??
      (isFirebaseConfigured && import.meta.env.MODE !== "test");
    const saved = loadSavedState(storage);
    const isHardwareId = (value: string) => /^AERIS-[A-F0-9]{8,12}$/i.test(value);
    const demoNotificationIds = new Set([
      "welcome",
      "maintenance",
      "automation",
      "connection",
    ]);

    const devices: Device[] = this.liveCloudMode
      ? []
      : Array.isArray(saved?.devices) &&
          saved.devices.length &&
          saved.devices.every(validDevice)
        ? saved.devices.map((device) => ({
            ...initialDevices[0],
            ...device,
            uv: device.interlockClosed && device.power ? device.uv : false,
          }))
        : initialDevices.map((device) => ({ ...device }));

    const settings = { ...initialSettings };
    const incoming = saved?.settings;
    if (incoming && typeof incoming === "object") {
      if (typeof incoming.name === "string")
        settings.name = incoming.name.slice(0, 80);
      if (typeof incoming.email === "string")
        settings.email = incoming.email.slice(0, 200);
      if (["light", "dark", "system"].includes(incoming.theme))
        settings.theme = incoming.theme;
      if (["en", "si"].includes(incoming.language))
        settings.language = incoming.language;
      if (Number.isFinite(incoming.tariff) && incoming.tariff >= 0)
        settings.tariff = incoming.tariff;
      if (
        typeof incoming.currency === "string" &&
        incoming.currency.length <= 8
      )
        settings.currency = incoming.currency;
      for (const key of [
        "notifications",
        "emailNotifications",
        "analyticsConsent",
        "rhCorrectionEnabled",
      ] as const)
        if (typeof incoming[key] === "boolean") settings[key] = incoming[key];
    }
    const selectedDeviceId = devices.some(
      (device) => device.id === saved?.selectedDeviceId,
    )
      ? saved!.selectedDeviceId!
      : (devices[0]?.id ?? "");
    for (const device of devices)
      this.histories.set(
        device.id,
        isHardwareId(device.id) ? [] : createHistory(device.id),
      );
    const selected = devices.find((device) => device.id === selectedDeviceId);
    const history = selectedDeviceId
      ? (this.histories.get(selectedDeviceId) ?? [])
      : [];
    this.deletedIds = Array.isArray(saved?.deletedNotificationIds)
      ? saved.deletedNotificationIds.filter(
          (value) => typeof value === "string",
        )
      : [];
    const readIds = Array.isArray(saved?.readNotificationIds)
      ? saved.readNotificationIds
      : [];
    const rawNotifications =
      Array.isArray(saved?.notifications) &&
      saved.notifications.every(validNotification)
        ? saved.notifications.slice(0, 100)
        : this.liveCloudMode
          ? []
          : initialNotifications();
    const notifications = this.liveCloudMode
      ? rawNotifications.filter((item) => !demoNotificationIds.has(item.id))
      : rawNotifications;
    this.state = {
      devices,
      devicesLoaded: !this.liveCloudMode,
      selectedDeviceId,
      settings,
      rules:
        Array.isArray(saved?.rules) && saved.rules.every(validRule)
          ? saved.rules
          : initialRules.map((rule) => ({ ...rule })),
      notifications: notifications
        .filter((item) => !this.deletedIds.includes(item.id))
        .map((item) => ({
          ...item,
          read: item.read || readIds.includes(item.id),
        })),
      readings: readingsFromHistory(history, Boolean(selected?.online)),
      history,
      command: null,
      connection: selected?.online ? "connected" : "offline",
      telemetrySource: this.liveCloudMode ? "live" : "demo",
      humidityCorrection: null,
      lastUpdated:
        history[history.length - 1]?.timestamp ?? new Date().toISOString(),
      toast: null,
    };
    if (this.liveCloudMode && Array.isArray(saved?.devices) && saved.devices.some((d) => !isHardwareId(d?.id ?? ""))) {
      // Purge any legacy simulated devices cached in localStorage on hosted origins
      this.persist();
    }
    if (isFirebaseConfigured) {
      for (const device of devices) {
        if (isHardwareId(device.id)) {
          this.subscribeDeviceRtdb(device.id);
        }
      }
      subscribeAuthState((user) => {
        this.userDevicesUnsub?.();
        this.userDevicesUnsub = undefined;
        this.userSettingsUnsub?.();
        this.userSettingsUnsub = undefined;
        this.currentUid = user?.uid ?? null;
        this.currentUserEmail = user?.email ?? null;
        if (!user) {
          if (this.liveCloudMode) {
            this.rtdbUnsubs.forEach((unsub) => unsub());
            this.rtdbUnsubs.clear();
            this.shareGuardUnsubs.forEach((unsub) => unsub());
            this.shareGuardUnsubs.clear();
            this.liveDevices.clear();
            this.liveAvailability.clear();
            this.liveCalibrating.clear();
            this.histories.clear();
            this.emit(
              {
                devices: [],
                devicesLoaded: true,
                selectedDeviceId: "",
                history: [],
                readings: readingsFromHistory([], false),
                telemetrySource: "live",
                connection: "offline",
                calibrating: false,
                humidityCorrection: null,
              },
              true,
            );
          }
          return;
        }
        if (this.liveCloudMode) {
          this.emit({ devicesLoaded: false });
          this.later(() => {
            if (this.currentUid === user.uid && !this.state.devicesLoaded) {
              this.emit({ devicesLoaded: true });
            }
          }, 5000);
        }
        void saveUserProfileInRtdb(user.uid, {
          name: user.displayName || this.state.settings.name,
          email: user.email || this.state.settings.email,
        }).catch(() => { });
        this.userSettingsUnsub = subscribeUserSettingsInRtdb<Settings>(
          user.uid,
          (cloudSettings) => {
            const nextSettings: Settings = { ...this.state.settings };
            if (typeof cloudSettings.name === "string")
              nextSettings.name = cloudSettings.name.slice(0, 80);
            if (typeof cloudSettings.email === "string")
              nextSettings.email = cloudSettings.email.slice(0, 200);
            if (
              cloudSettings.theme &&
              ["light", "dark", "system"].includes(cloudSettings.theme)
            )
              nextSettings.theme = cloudSettings.theme;
            if (
              cloudSettings.language &&
              ["en", "si"].includes(cloudSettings.language)
            )
              nextSettings.language = cloudSettings.language;
            if (
              typeof cloudSettings.tariff === "number" &&
              Number.isFinite(cloudSettings.tariff) &&
              cloudSettings.tariff >= 0
            )
              nextSettings.tariff = cloudSettings.tariff;
            if (
              typeof cloudSettings.currency === "string" &&
              cloudSettings.currency.length <= 8
            )
              nextSettings.currency = cloudSettings.currency;
            if (typeof cloudSettings.notifications === "boolean")
              nextSettings.notifications = cloudSettings.notifications;
            if (typeof cloudSettings.emailNotifications === "boolean")
              nextSettings.emailNotifications =
                cloudSettings.emailNotifications;
            if (typeof cloudSettings.analyticsConsent === "boolean")
              nextSettings.analyticsConsent = cloudSettings.analyticsConsent;
            if (typeof cloudSettings.rhCorrectionEnabled === "boolean")
              nextSettings.rhCorrectionEnabled =
                cloudSettings.rhCorrectionEnabled;
            this.emit({ settings: nextSettings }, true);
          },
        );
        this.userDevicesUnsub = subscribeUserDevicesInRtdb(
          user.uid,
          (cloudDevices) => {
            const hardwareCloudDevices = cloudDevices.filter((cd) =>
              isHardwareId(cd.id),
            );
            const nextDevices: Device[] = hardwareCloudDevices.map((cd) => {
              const normalizedId = cd.id.toUpperCase();
              const existing = this.state.devices.find(
                (d) => d.id.toUpperCase() === normalizedId,
              );
              if (existing) {
                return {
                  ...existing,
                  id: normalizedId,
                  name: cd.name,
                  room: cd.room,
                  shared: cd.shared,
                  sharedBy: cd.sharedBy,
                  firmware:
                    existing.firmware === "0.9.4-demo"
                      ? "1.0.0"
                      : existing.firmware,
                };
              }
              return {
                ...initialDevices[0],
                id: normalizedId,
                name: cd.name,
                room: cd.room,
                shared: cd.shared,
                sharedBy: cd.sharedBy,
                firmware: "1.0.0",
                online: false,
                operatingHours: 0,
                filterLife: 100,
              };
            });
            this.shareGuardUnsubs.forEach((unsub) => unsub());
            this.shareGuardUnsubs.clear();
            for (const d of nextDevices) {
              if (!this.histories.has(d.id)) {
                this.histories.set(d.id, []);
              }
              this.subscribeDeviceRtdb(d.id);
              if (d.shared && user.email) {
                const unsubGuard = subscribeDeviceShareMembershipInRtdb(
                  d.id,
                  user.email,
                  () => {
                    this.removeDevice(d.id);
                  },
                );
                this.shareGuardUnsubs.set(d.id, unsubGuard);
              }
            }
            const nextSelectedId = nextDevices.some(
              (d) => d.id === this.state.selectedDeviceId,
            )
              ? this.state.selectedDeviceId
              : (nextDevices[0]?.id ?? "");
            const nextHistory = nextSelectedId
              ? (this.histories.get(nextSelectedId) ?? [])
              : [];
            const nextSelected = nextDevices.find(
              (d) => d.id === nextSelectedId,
            );
            this.emit(
              {
                devices: nextDevices,
                devicesLoaded: true,
                selectedDeviceId: nextSelectedId,
                history: nextHistory,
                connection: nextSelected?.online ? "connected" : "offline",
                telemetrySource: "live",
                readings: nextSelected
                  ? readingsFromHistory(
                      nextHistory,
                      nextSelected.online,
                      this.liveAvailability.get(nextSelected.id),
                    )
                  : readingsFromHistory([], false),
              },
              true,
            );
          },
        );
      });
    }
  }

  getSnapshot = () => this.state;
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    if (!this.interval) this.interval = setInterval(this.tick, 5000);
    return () => {
      this.listeners.delete(listener);
      if (!this.listeners.size && this.interval) {
        clearInterval(this.interval);
        this.interval = undefined;
      }
    };
  };
  private persist() {
    const { devices, selectedDeviceId, settings, rules, notifications } =
      this.state;
    saveState(this.storage, {
      version: 1,
      devices,
      selectedDeviceId,
      settings,
      rules,
      notifications,
      readNotificationIds: notifications
        .filter((item) => item.read)
        .map((item) => item.id),
      deletedNotificationIds: this.deletedIds,
    });
  }
  private emit(patch: Partial<AppState>, persist = false) {
    this.state = { ...this.state, ...patch };
    if (persist) this.persist();
    this.listeners.forEach((listener) => listener());
  }
  private later(callback: () => void, delay: number) {
    const timer = setTimeout(() => {
      this.commandTimers.delete(timer);
      callback();
    }, delay);
    this.commandTimers.add(timer);
  }
  private selected() {
    return this.state.devices.find(
      (device) => device.id === this.state.selectedDeviceId,
    )!;
  }
  private addNotification(
    title: string,
    message: string,
    severity: AppNotification["severity"],
    category: string,
  ) {
    if (!this.state.settings.notifications) return;
    const notification: AppNotification = {
      id: id(),
      title,
      message,
      severity,
      category,
      timestamp: new Date().toISOString(),
      read: false,
    };
    this.emit(
      {
        notifications: [notification, ...this.state.notifications].slice(
          0,
          100,
        ),
      },
      true,
    );
  }

  private applyLivePayload(
    deviceId: string,
    payload: LiveTelemetryPayload,
    replaceLatest = false,
  ) {
    if (!payload || typeof payload !== "object" || !payload.sensors) return;
    const sensors = payload.sensors;
    const isCalibrating = Boolean(payload.calibrating);
    const isSgp41Conditioning = Boolean(payload.sgp41Conditioning);
    const calRemaining =
      typeof payload.calibrationRemainingSec === "number"
        ? payload.calibrationRemainingSec
        : 0;
    const tpsVal =
      typeof sensors.typicalParticleSize === "number"
        ? sensors.typicalParticleSize
        : typeof sensors.tps === "number"
          ? sensors.tps
          : undefined;
    const rawVocIndex =
      typeof sensors.vocIndex === "number"
        ? sensors.vocIndex
        : typeof sensors.tvoc === "number" && typeof sensors.tvocUgM3 !== "number"
          ? sensors.tvoc
          : undefined;
    const tvocVal =
      typeof sensors.tvocUgM3 === "number"
        ? sensors.tvocUgM3
        : typeof rawVocIndex === "number"
          ? vocIndexToWellUgM3(rawVocIndex)
          : undefined;
    const noxVal =
      typeof sensors.noxIndex === "number"
        ? sensors.noxIndex
        : typeof sensors.nox === "number"
          ? sensors.nox
          : undefined;
    const signature = `${payload.updatedAt ?? ""}|${payload.uptimeMs ?? ""}|${isCalibrating ? "cal" : "run"}|${sensors.pm25 ?? ""}|${sensors.temperature ?? ""}|${tvocVal ?? ""}|${noxVal ?? ""}`;
    const prevSignature = this.lastLiveSignature.get(deviceId);
    this.lastLiveSignature.set(deviceId, signature);

    const parsedUpdatedAt =
      typeof payload.updatedAt === "string"
        ? Date.parse(payload.updatedAt)
        : NaN;
    const isStaleInitialSnapshot =
      !replaceLatest &&
      !prevSignature &&
      Number.isFinite(parsedUpdatedAt) &&
      Date.now() - parsedUpdatedAt > 25000;

    const availability: Partial<Record<SensorKey, boolean>> = {
      pm1: payload.available?.pm1 ?? typeof sensors.pm1 === "number",
      pm25: payload.available?.pm25 ?? typeof sensors.pm25 === "number",
      pm10: payload.available?.pm10 ?? typeof sensors.pm10 === "number",
      tps: payload.available?.tps ?? typeof tpsVal === "number",
      co2: payload.available?.co2 ?? typeof sensors.co2 === "number",
      tvoc: payload.available?.tvoc ?? (typeof tvocVal === "number" || isSgp41Conditioning),
      nox: payload.available?.nox ?? (typeof noxVal === "number" || isSgp41Conditioning),
      temperature:
        payload.available?.temperature ??
        typeof sensors.temperature === "number",
      humidity:
        payload.available?.humidity ?? typeof sensors.humidity === "number",
    };
    const rawPm1 = typeof sensors.pm1 === "number" ? sensors.pm1 : 0;
    const rawPm25 = typeof sensors.pm25 === "number" ? sensors.pm25 : 0;
    const rawPm10 = typeof sensors.pm10 === "number" ? sensors.pm10 : 0;
    const rawHumidity =
      typeof sensors.humidity === "number" ? sensors.humidity : 0;

    const rhEnabled = this.state.settings.rhCorrectionEnabled !== false;
    const correction = rhEnabled
      ? computeDynamicHumidityCorrection({
          humidity: rawHumidity,
          pm1: rawPm1,
          pm25: rawPm25,
          pm10: rawPm10,
          humidityAvailable: Boolean(availability.humidity),
          pmAvailable: Boolean(availability.pm25),
          override: payload.humidityCorrection,
        })
      : {
          active: false,
          highSwelling: false,
          pm1: rawPm1,
          pm25: rawPm25,
          pm10: rawPm10,
          humidityCorrection: null,
        };
    const { pm1, pm25, pm10, humidityCorrection } = correction;
    const rhSwellingActive = correction.active;

    const timestamp = Number.isFinite(parsedUpdatedAt)
      ? payload.updatedAt!
      : new Date().toISOString();
    const device = this.state.devices.find((d) => d.id === deviceId);
    if (!device) return;
    const fan =
      device.mode === "turbo"
        ? 5
        : device.mode === "sleep" || device.mode === "eco"
          ? 1
          : device.fanSpeed;
    const point: HistoryPoint = {
      timestamp,
      pm1,
      pm25,
      pm10,
      tps: tpsVal ?? 0,
      co2: typeof sensors.co2 === "number" ? sensors.co2 : 0,
      tvoc: tvocVal ?? 0,
      nox: noxVal ?? 0,
      temperature:
        typeof sensors.temperature === "number" ? sensors.temperature : 0,
      humidity: rawHumidity,
      aqi: calculateAqi(pm25, pm10),
      power: device.power
        ? Math.round((5 + fan * 5.4 + (device.uv ? 3 : 0)) * 10) / 10
        : 0.4,
    };
    this.liveDevices.add(deviceId);
    this.liveAvailability.set(deviceId, availability);
    if (isCalibrating && !isStaleInitialSnapshot) {
      this.liveCalibrating.set(deviceId, calRemaining);
    } else {
      this.liveCalibrating.delete(deviceId);
    }
    if (!isStaleInitialSnapshot && !replaceLatest) {
      this.lastLiveAt.set(deviceId, Date.now());
    }
    const isOnlineNow = replaceLatest
      ? device.online
      : !isStaleInitialSnapshot;
    const existingHistory = this.histories.get(deviceId) ?? [];
    const history =
      isCalibrating && !availability.pm25
        ? existingHistory
        : replaceLatest && existingHistory.length > 0
          ? [...existingHistory.slice(0, -1), point]
          : [...existingHistory, point].slice(-2200);
    this.histories.set(deviceId, history);

    const correctedKeys: SensorKey[] | undefined = rhSwellingActive
      ? ["pm1", "pm25", "pm10"]
      : undefined;
    const calibratingList: SensorKey[] = [];
    if (isCalibrating && isOnlineNow) {
      calibratingList.push("pm1", "pm25", "pm10", "tps");
    }
    if (isSgp41Conditioning && isOnlineNow) {
      calibratingList.push("tvoc", "nox");
    }
    const calibratingKeys: SensorKey[] | undefined =
      calibratingList.length > 0 ? calibratingList : undefined;

    const devices = this.state.devices.map((d) => {
      if (d.id !== deviceId) return d;
      const nextOnline = isOnlineNow;
      const hasPending = this.deviceCommands.get(deviceId)?.status === "pending";
      const recentlySentControl =
        Date.now() - (this.lastControlSentAt.get(deviceId) ?? 0) < 8000;
      if (
        !hasPending &&
        !recentlySentControl &&
        payload.control &&
        typeof payload.control === "object"
      ) {
        const nextMode =
          payload.control.mode && VALID_MODES.includes(payload.control.mode)
            ? payload.control.mode
            : d.mode;
        const nextPower =
          typeof payload.control.power === "boolean"
            ? payload.control.power
            : d.power;
        const nextFan =
          typeof payload.control.fanSpeed === "number" &&
          payload.control.fanSpeed >= 1 &&
          payload.control.fanSpeed <= 5
            ? payload.control.fanSpeed
            : d.fanSpeed;
        const nextFanPercent =
          typeof payload.control.fanPercent === "number" &&
          Number.isFinite(payload.control.fanPercent) &&
          payload.control.fanPercent >= 0 &&
          payload.control.fanPercent <= 100
            ? Math.round(payload.control.fanPercent)
            : d.fanPercent;
        const nextUv =
          typeof payload.control.uv === "boolean"
            ? (nextPower && d.interlockClosed ? payload.control.uv : false)
            : d.uv;
        const nextAroma =
          typeof payload.control.aroma === "boolean"
            ? payload.control.aroma
            : d.aroma;
        const nextChildLock =
          typeof payload.control.childLock === "boolean"
            ? payload.control.childLock
            : d.childLock;
        const nextBrightness =
          typeof payload.control.brightness === "number" &&
          Number.isFinite(payload.control.brightness) &&
          payload.control.brightness >= 0 &&
          payload.control.brightness <= 100
            ? Math.round(payload.control.brightness)
            : d.brightness;
        return {
          ...d,
          online: nextOnline,
          power: nextPower,
          mode: nextMode,
          fanSpeed: nextFan,
          fanPercent: nextFanPercent,
          uv: nextUv,
          aroma: nextAroma,
          childLock: nextChildLock,
          brightness: nextBrightness,
        };
      }
      if (nextOnline && !isCalibrating && d.mode === "auto") {
        const autoFan =
          pm25 <= 9 ? 1 : pm25 <= 25 ? 2 : pm25 <= 50 ? 3 : 5;
        return { ...d, online: nextOnline, fanSpeed: autoFan };
      }
      return { ...d, online: nextOnline };
    });
    if (deviceId === this.state.selectedDeviceId) {
      this.emit({
        devices,
        history,
        readings: readingsFromHistory(
          history,
          isOnlineNow,
          availability,
          correctedKeys,
          calibratingKeys,
        ),
        telemetrySource: "live",
        calibrating: isCalibrating && isOnlineNow,
        calibrationRemainingSec: calRemaining,
        humidityCorrection,
        connection: isOnlineNow ? "connected" : "offline",
        lastUpdated: timestamp,
      });
      if (isOnlineNow && !isCalibrating && !replaceLatest) {
        if (correction.highSwelling) {
          const rhKey = `${deviceId}:rh-swelling`;
          if (Date.now() - (this.cooldown.get(rhKey) ?? 0) > 15 * 60000) {
            this.cooldown.set(rhKey, Date.now());
            this.addNotification(
              "High Humidity Aerosol Swelling",
              `Humidity is ${point.humidity.toFixed(2)}% (growth factor ${humidityCorrection?.growthFactor.toFixed(2)}×). Displaying RH-corrected particulate readings (PM2.5: ${pm25.toFixed(2)} µg/m³).`,
              "warning",
              "air-quality",
            );
          }
        }
        this.evaluateRules(
          devices.find((d) => d.id === deviceId)!,
          point,
          Date.now(),
        );
      }
    } else {
      this.emit({ devices });
    }
  }

  private applyRemoteControl(
    deviceId: string,
    control: NonNullable<LiveTelemetryPayload["control"]>,
  ) {
    if (!control || typeof control !== "object") return;
    if (this.deviceCommands.get(deviceId)?.status === "pending") return;
    if (Date.now() - (this.lastControlSentAt.get(deviceId) ?? 0) < 3000) return;

    let changed = false;
    const devices = this.state.devices.map((d) => {
      if (d.id !== deviceId) return d;
      const nextPower =
        typeof control.power === "boolean" ? control.power : d.power;
      const nextMode =
        control.mode && VALID_MODES.includes(control.mode)
          ? control.mode
          : d.mode;
      const nextFan =
        typeof control.fanSpeed === "number" &&
        control.fanSpeed >= 1 &&
        control.fanSpeed <= 5
          ? control.fanSpeed
          : d.fanSpeed;
      const nextFanPercent =
        typeof control.fanPercent === "number" &&
        Number.isFinite(control.fanPercent) &&
        control.fanPercent >= 0 &&
        control.fanPercent <= 100
          ? Math.round(control.fanPercent)
          : d.fanPercent;
      const nextUv =
        typeof control.uv === "boolean"
          ? (nextPower && d.interlockClosed ? control.uv : false)
          : d.uv;
      const nextAroma =
        typeof control.aroma === "boolean" ? control.aroma : d.aroma;
      const nextChildLock =
        typeof control.childLock === "boolean" ? control.childLock : d.childLock;
      const nextBrightness =
        typeof control.brightness === "number" &&
        Number.isFinite(control.brightness) &&
        control.brightness >= 0 &&
        control.brightness <= 100
          ? Math.round(control.brightness)
          : d.brightness;
      if (
        nextPower !== d.power ||
        nextMode !== d.mode ||
        nextFan !== d.fanSpeed ||
        nextFanPercent !== d.fanPercent ||
        nextUv !== d.uv ||
        nextAroma !== d.aroma ||
        nextChildLock !== d.childLock ||
        nextBrightness !== d.brightness
      ) {
        changed = true;
        return {
          ...d,
          power: nextPower,
          mode: nextMode,
          fanSpeed: nextFan,
          fanPercent: nextFanPercent,
          uv: nextUv,
          aroma: nextAroma,
          childLock: nextChildLock,
          brightness: nextBrightness,
        };
      }
      return d;
    });
    if (changed) {
      this.emit({ devices });
    }
  }

  private subscribeDeviceRtdb(deviceId: string) {
    if (this.rtdbUnsubs.has(deviceId)) return;
    try {
      const unsubLive = subscribeRtdbValue<LiveTelemetryPayload>(
        `devices/${deviceId}/live`,
        (payload) => {
          if (!payload || typeof payload !== "object" || !payload.sensors) return;
          this.lastRawPayloads.set(deviceId, payload);
          this.applyLivePayload(deviceId, payload, false);
        },
        () => {
          // Keep local fallback active if RTDB listener errors
        },
      );
      const unsubControl = subscribeRtdbValue<
        NonNullable<LiveTelemetryPayload["control"]>
      >(
        `devices/${deviceId}/control`,
        (control) => {
          if (!control || typeof control !== "object") return;
          this.applyRemoteControl(deviceId, control);
        },
        () => {
          // Ignore control listener errors in offline mode
        },
      );
      this.rtdbUnsubs.set(deviceId, () => {
        unsubLive();
        unsubControl();
      });
    } catch {
      // Ignore if RTDB is unavailable in test/offline environments
    }
  }

  /** Public for deterministic simulation tests; production interval calls every 5s. */
  tick = () => {
    this.ticks++;
    const now = Date.now();
    const devices = this.state.devices.map((device) => {
      const lastLive = this.lastLiveAt.get(device.id);
      if (
        /^AERIS-[A-F0-9]{8,12}$/.test(device.id) &&
        lastLive !== undefined &&
        now - lastLive > 20000
      ) {
        return { ...device, online: false };
      }
      if (!device.online || !device.power) return device;
      const next = {
        ...device,
        operatingHours: device.operatingHours + 5 / 3600,
      };
      if (next.mode === "auto") {
        const history = this.histories.get(device.id);
        const latestPoint = history?.[history.length - 1];
        if (latestPoint) {
          const particles = latestPoint.pm25;
          next.fanSpeed =
            particles <= 9 ? 1 : particles <= 25 ? 2 : particles <= 50 ? 3 : 5;
        }
      }
      return next;
    });
    for (const device of devices) {
      if (
        this.liveCloudMode ||
        this.currentUid !== null ||
        !device.online ||
        /^AERIS-[A-F0-9]{8,12}$/.test(device.id) ||
        this.liveDevices.has(device.id) ||
        (device.id === this.state.selectedDeviceId &&
          this.state.connection !== "connected")
      )
        continue;
      const history = this.histories.get(device.id)!;
      const next = [...history, makeLivePoint(device, this.ticks, now)];
      // Keep month history stable; compress live updates to five-minute buckets.
      if (next.length > 2200) {
        const cutoff = now - 3600000;
        const compact = next.filter(
          (point, index) =>
            Date.parse(point.timestamp) >= cutoff ||
            index === 0 ||
            Math.floor(Date.parse(point.timestamp) / 300000) !==
            Math.floor(Date.parse(next[index - 1].timestamp) / 300000),
        );
        this.histories.set(
          device.id,
          compact.filter(
            (point) => Date.parse(point.timestamp) >= now - 33 * 86400000,
          ),
        );
      } else this.histories.set(device.id, next);
    }
    const selected = devices.find(
      (device) => device.id === this.state.selectedDeviceId,
    );
    if (!selected) return;
    const history = this.histories.get(selected.id) ?? [];
    const latest = history[history.length - 1];
    const isOnline = selected.online && (this.currentUid !== null || this.state.connection === "connected");
    this.emit({
      devices,
      history,
      readings: readingsFromHistory(
        history,
        isOnline,
        this.liveAvailability.get(selected.id),
      ),
      connection: selected.online
        ? this.state.connection === "reconnecting"
          ? "reconnecting"
          : "connected"
        : "offline",
      telemetrySource:
        this.liveCloudMode ||
        this.currentUid !== null ||
        this.liveDevices.has(selected.id)
          ? "live"
          : "demo",
      lastUpdated: latest?.timestamp ?? this.state.lastUpdated,
    });
    if (latest) this.evaluateRules(selected, latest, now);
  };

  private evaluateRules(device: Device, latest: HistoryPoint, now: number) {
    // Automatically return rule-boosted Turbo back to Auto once air quality recovers (25% hysteresis)
    if (
      this.autoBoostedDevices.has(device.id) &&
      device.online &&
      device.power &&
      device.mode === "turbo" &&
      this.deviceCommands.get(device.id)?.status !== "pending"
    ) {
      const turboSensorRules = this.state.rules.filter(
        (r) =>
          r.enabled &&
          r.action === "turbo" &&
          (r.sensor === "pm25" || r.sensor === "aqi"),
      );
      const recovered = turboSensorRules.every(
        (r) => latest[r.sensor as "pm25" | "aqi"] <= r.threshold * 0.75,
      );
      if (recovered) {
        this.autoBoostedDevices.delete(device.id);
        this.addNotification(
          "Returned to Auto mode",
          `${device.name} air quality recovered (PM2.5 ${latest.pm25.toFixed(1)} µg/m³). Returning from Turbo to Auto mode.`,
          "success",
          "automation",
        );
        this.suppressAutoBoostReset = true;
        this.sendCommand({ mode: "auto", power: true });
        this.suppressAutoBoostReset = false;
        return;
      }
    }

    for (const rule of this.state.rules) {
      const key = `${device.id}:${rule.id}`;
      const cooldown = rule.sensor === "time" ? 20 * 3600000 : 10 * 60000;
      if (
        now - (this.cooldown.get(key) ?? 0) < cooldown ||
        !shouldRunRule(rule, device, latest, new Date(now))
      )
        continue;
      if (
        rule.action !== "notify" &&
        this.deviceCommands.get(device.id)?.status === "pending"
      )
        continue;
      this.cooldown.set(key, now);
      this.addNotification(
        "Automation activated",
        `${rule.name}: ${rule.action === "notify" ? "your configured condition was detected" : `${rule.action} mode requested`} for ${device.name}.`,
        "info",
        "automation",
      );
      if (rule.action !== "notify") {
        if (
          rule.action === "turbo" &&
          (rule.sensor === "pm25" || rule.sensor === "aqi") &&
          device.mode === "auto"
        ) {
          this.autoBoostedDevices.add(device.id);
        }
        this.suppressAutoBoostReset = true;
        this.sendCommand({ mode: rule.action, power: true });
        this.suppressAutoBoostReset = false;
      }
    }
  }

  selectDevice = (deviceId: string) => {
    const device = this.state.devices.find((item) => item.id === deviceId);
    if (!device) return;
    const history = this.histories.get(deviceId)!;
    this.emit(
      {
        selectedDeviceId: deviceId,
        history,
        readings: readingsFromHistory(
          history,
          device.online,
          this.liveAvailability.get(deviceId),
        ),
        telemetrySource: this.liveDevices.has(deviceId) ? "live" : "demo",
        lastUpdated:
          history[history.length - 1]?.timestamp ?? this.state.lastUpdated,
        connection: device.online
          ? "connected"
          : this.recoveringDevices.has(deviceId)
            ? "reconnecting"
            : "offline",
        command: this.deviceCommands.get(deviceId) ?? null,
      },
      true,
    );
  };

  sendCommand = (patch: Partial<Device>) => {
    const device = this.selected();
    if (!device) return;
    if (
      !this.suppressAutoBoostReset &&
      (patch.mode !== undefined || patch.power === false)
    ) {
      this.autoBoostedDevices.delete(device.id);
    }
    if (this.deviceCommands.get(device.id)?.status === "pending") {
      this.notify(
        "This device already has a command awaiting a simulated acknowledgement.",
      );
      return;
    }
    const requestId = id();
    const command = {
      id: requestId,
      deviceId: device.id,
      requestedAt: new Date().toISOString(),
      status: "pending" as const,
      message: "Command requested. Waiting for the simulated device…",
    };
    const rejection =
      this.state.connection !== "connected"
        ? "Device is offline. Reconnect before sending a command."
        : validateCommand(device, patch);
    if (rejection) {
      const rejected: DeviceCommand = {
        ...command,
        status: "rejected",
        message: rejection,
      };
      this.deviceCommands.set(device.id, rejected);
      this.emit({ command: rejected });
      this.notify(rejection);
      return;
    }
    this.deviceCommands.set(device.id, command);
    this.emit({ command });
    this.later(() => {
      const latestDevice = this.state.devices.find(
        (item) => item.id === device.id,
      );
      if (!latestDevice || this.deviceCommands.get(device.id)?.id !== requestId)
        return;
      const reason = validateCommand(latestDevice, patch);
      if (reason) {
        const rejected: DeviceCommand = {
          ...command,
          status: "rejected",
          message: reason,
        };
        this.deviceCommands.set(device.id, rejected);
        if (this.state.selectedDeviceId === device.id)
          this.emit({ command: rejected });
        this.notify(reason);
        return;
      }
      const confirmed = confirmedDeviceState(latestDevice, patch);
      const isHardware = /^AERIS-[A-F0-9]{8,12}$/i.test(confirmed.id);
      if (this.liveCloudMode && isHardware) {
        this.lastControlSentAt.set(confirmed.id, Date.now());
        void updateRtdbValues(`devices/${confirmed.id}/control`, {
          power: confirmed.power,
          mode: confirmed.mode,
          fanSpeed: confirmed.fanSpeed,
          fanPercent:
            confirmed.fanPercent ?? fanStageToPercent(confirmed.fanSpeed),
          uv: confirmed.uv,
          aroma: confirmed.aroma,
          childLock: confirmed.childLock,
          brightness: confirmed.brightness,
          updatedAt: new Date().toISOString(),
        }).catch(() => {});
      }
      const acknowledgement: DeviceCommand = {
        ...command,
        status: "confirmed",
        message: isHardware
          ? "Command sent to purifier."
          : "Confirmed by the simulated device. No physical hardware is connected.",
      };
      this.deviceCommands.set(device.id, acknowledgement);
      this.emit(
        {
          devices: this.state.devices.map((item) =>
            item.id === confirmed.id ? confirmed : item,
          ),
          ...(this.state.selectedDeviceId === device.id
            ? { command: acknowledgement }
            : {}),
        },
        true,
      );
      this.notify(
        isHardware
          ? "Purifier mode updated."
          : "Simulated device confirmed your settings.",
      );
    }, 850);
  };

  updateDevice = (deviceId: string, patch: Partial<Device>) => {
    const safe: Partial<Device> = {};
    if (typeof patch.name === "string" && patch.name.trim())
      safe.name = patch.name.trim().slice(0, 60);
    if (typeof patch.room === "string" && patch.room.trim())
      safe.room = patch.room.trim().slice(0, 60);
    if (typeof patch.online === "boolean") safe.online = patch.online;
    if (typeof patch.interlockClosed === "boolean") {
      safe.interlockClosed = patch.interlockClosed;
      if (!patch.interlockClosed) safe.uv = false;
    }
    const devices = this.state.devices.map((device) =>
      device.id === deviceId ? { ...device, ...safe } : device,
    );
    const selected = devices.find(
      (device) => device.id === this.state.selectedDeviceId,
    );
    if (!selected) return;
    this.emit(
      {
        devices,
        connection: selected.online
          ? "connected"
          : this.recoveringDevices.has(selected.id)
            ? "reconnecting"
            : "offline",
        readings: readingsFromHistory(
          this.state.history,
          selected.online,
          this.liveAvailability.get(selected.id),
        ),
      },
      true,
    );
    if (this.currentUid && /^AERIS-[A-F0-9]{8,12}$/i.test(deviceId)) {
      const updated = devices.find((d) => d.id === deviceId);
      if (updated) {
        void registerUserDeviceInRtdb(this.currentUid, {
          id: updated.id,
          name: updated.name,
          room: updated.room,
          serialNumber: updated.id,
        }).catch(() => { });
      }
    }
    this.notify("Device details updated locally.");
  };

  addDevice = (name: string, room: string, serialNumber?: string) => {
    if (!name.trim() || !room.trim()) {
      this.notify("Enter a device name and room.");
      return;
    }
    if (this.state.devices.length >= 12) {
      this.notify("The demo supports up to 12 devices.");
      return;
    }
    const normalizedSerial = serialNumber?.trim().toUpperCase();
    const isHardwareSerial =
      typeof normalizedSerial === "string" &&
      /^AERIS-[A-F0-9]{8,12}$/.test(normalizedSerial);
    if (this.liveCloudMode && !isHardwareSerial) {
      this.notify(
        "Enter a valid OxyNest purifier Serial Number (e.g. AERIS-3C61051AB2C4).",
      );
      return;
    }
    if (
      isHardwareSerial &&
      this.state.devices.some((d) => d.id === normalizedSerial)
    ) {
      this.selectDevice(normalizedSerial);
      this.notify(`Device ${normalizedSerial} is already paired.`);
      return;
    }
    const device: Device = {
      ...initialDevices[0],
      id: isHardwareSerial ? normalizedSerial : id(),
      name: name.trim().slice(0, 60),
      room: room.trim().slice(0, 60),
      firmware: isHardwareSerial ? "1.0.0" : initialDevices[0].firmware,
      online: !isHardwareSerial,
      operatingHours: 0,
      filterLife: 100,
    };
    this.histories.set(
      device.id,
      isHardwareSerial ? [] : createHistory(device.id),
    );
    this.emit(
      { devices: [...this.state.devices, device], devicesLoaded: true },
      true,
    );
    if (isHardwareSerial && isFirebaseConfigured) {
      this.subscribeDeviceRtdb(device.id);
    }
    this.selectDevice(device.id);
    this.notify(
      isHardwareSerial
        ? `Purifier ${device.id} paired.`
        : "Demo pairing complete. No Wi-Fi credentials were requested or stored.",
    );
  };
  removeDevice = (deviceId: string) => {
    const target = this.state.devices.find((d) => d.id === deviceId);
    if (!target) return;
    this.rtdbUnsubs.get(deviceId)?.();
    this.rtdbUnsubs.delete(deviceId);
    this.histories.delete(deviceId);
    this.liveDevices.delete(deviceId);
    this.liveAvailability.delete(deviceId);
    this.deviceCommands.delete(deviceId);
    this.recoveringDevices.delete(deviceId);

    const devices = this.state.devices.filter((d) => d.id !== deviceId);
    const nextSelectedId =
      this.state.selectedDeviceId === deviceId
        ? (devices[0]?.id ?? "")
        : this.state.selectedDeviceId;
    const nextHistory = nextSelectedId
      ? (this.histories.get(nextSelectedId) ?? [])
      : [];
    const nextSelected = devices.find((d) => d.id === nextSelectedId);

    this.emit(
      {
        devices,
        selectedDeviceId: nextSelectedId,
        history: nextHistory,
        readings: nextSelected
          ? readingsFromHistory(
              nextHistory,
              nextSelected.online,
              this.liveAvailability.get(nextSelected.id),
            )
          : readingsFromHistory([], false),
        telemetrySource:
          nextSelectedId && this.liveDevices.has(nextSelectedId)
            ? "live"
            : "demo",
        connection: nextSelected?.online ? "connected" : "offline",
        command: nextSelectedId
          ? (this.deviceCommands.get(nextSelectedId) ?? null)
          : null,
        lastUpdated:
          nextHistory[nextHistory.length - 1]?.timestamp ??
          this.state.lastUpdated,
      },
      true,
    );

    if (this.currentUid && /^AERIS-[A-F0-9]{8,12}$/.test(deviceId)) {
      void removeDeviceInRtdb(
        this.currentUid,
        deviceId,
        this.currentUserEmail ?? undefined,
      ).catch(() => {});
    }
    this.notify(`${target.name} removed.`);
  };
  markRead = (notificationId?: string) =>
    this.emit(
      {
        notifications: this.state.notifications.map((item) =>
          !notificationId || item.id === notificationId
            ? { ...item, read: true }
            : item,
        ),
      },
      true,
    );
  deleteNotification = (notificationId: string) => {
    this.deletedIds.push(notificationId);
    this.emit(
      {
        notifications: this.state.notifications.filter(
          (item) => item.id !== notificationId,
        ),
      },
      true,
    );
  };
  addRule = (rule: Omit<AutomationRule, "id">) => {
    const next = { ...rule, id: id(), name: rule.name.trim().slice(0, 80) };
    if (!next.name || !validRule(next) || next.threshold < 0) {
      this.notify("Check the rule name, threshold, and time.");
      return;
    }
    this.emit({ rules: [...this.state.rules, next] }, true);
    this.notify("Automation rule created for the selected demo purifier.");
  };
  updateRule = (ruleId: string, patch: Partial<AutomationRule>) => {
    const rules = this.state.rules.map((rule) =>
      rule.id === ruleId ? { ...rule, ...patch, id: ruleId } : rule,
    );
    if (!rules.every(validRule)) {
      this.notify("The automation rule contains invalid values.");
      return;
    }
    this.emit({ rules }, true);
  };
  deleteRule = (ruleId: string) => {
    this.emit(
      { rules: this.state.rules.filter((rule) => rule.id !== ruleId) },
      true,
    );
    this.notify("Automation rule deleted.");
  };
  updateSettings = (patch: Partial<Settings>) => {
    const next = { ...this.state.settings, ...patch };
    if (!Number.isFinite(next.tariff) || next.tariff < 0) {
      this.notify("Enter a valid non-negative electricity tariff.");
      return;
    }
    if (
      !["light", "dark", "system"].includes(next.theme) ||
      !["en", "si"].includes(next.language)
    )
      return;
    this.emit({ settings: next }, true);
    if (patch.rhCorrectionEnabled !== undefined) {
      const latestRaw = this.lastRawPayloads.get(this.state.selectedDeviceId);
      if (latestRaw) {
        this.applyLivePayload(this.state.selectedDeviceId, latestRaw, true);
      }
    }
    if (this.currentUid) {
      void saveUserSettingsInRtdb(this.currentUid, next).catch(() => { });
    }
  };
  resetFilter = () => {
    if (!this.selected()) return;
    this.emit(
      {
        devices: this.state.devices.map((device) =>
          device.id === this.state.selectedDeviceId
            ? { ...device, filterLife: 100 }
            : device,
        ),
      },
      true,
    );
    this.addNotification(
      "Filter replacement recorded",
      "Your selected purifier filter estimate was reset to 100%. Replacement recorded in this browser only.",
      "success",
      "maintenance",
    );
    this.notify("Filter replacement recorded. Estimated life reset to 100%.");
  };
  simulateConnection = () => {
    const deviceId = this.state.selectedDeviceId;
    if (/^AERIS-[A-F0-9]{8,12}$/.test(deviceId)) return;
    if (this.recoveringDevices.has(deviceId)) return;
    this.recoveringDevices.add(deviceId);
    const original = this.selected();
    if (!original) return;
    this.emit({
      connection: "offline",
      devices: this.state.devices.map((device) =>
        device.id === deviceId
          ? { ...device, online: false, uv: false }
          : device,
      ),
      readings: readingsFromHistory(this.state.history, false),
    });
    this.addNotification(
      "Demo device disconnected",
      `${original.name} temporarily stopped sending telemetry. Last readings remain visible and are marked unavailable.`,
      "warning",
      "connection",
    );
    this.later(() => {
      if (this.state.selectedDeviceId === deviceId)
        this.emit({ connection: "reconnecting" });
    }, 1800);
    this.later(() => {
      this.recoveringDevices.delete(deviceId);
      this.emit({
        devices: this.state.devices.map((device) =>
          device.id === deviceId ? { ...device, online: true } : device,
        ),
        ...(this.state.selectedDeviceId === deviceId
          ? { connection: "connected" as const }
          : {}),
      });
      this.tick();
      this.addNotification(
        "Connection restored",
        `${original.name} is back online. Simulated readings have resumed.`,
        "success",
        "connection",
      );
      this.notify("Connection recovered. Demo readings are updating again.");
    }, 4200);
  };
  notify = (message: string) => {
    if (this.toastTimer) clearTimeout(this.toastTimer);
    this.emit({ toast: message });
    this.toastTimer = setTimeout(this.clearToast, 5000);
  };
  clearToast = () => this.emit({ toast: null });
  dispose = () => {
    if (this.interval) clearInterval(this.interval);
    this.interval = undefined;
    if (this.toastTimer) clearTimeout(this.toastTimer);
    this.commandTimers.forEach((timer) => clearTimeout(timer));
    this.commandTimers.clear();
    this.listeners.clear();
  };
}
