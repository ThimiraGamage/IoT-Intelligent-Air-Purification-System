export const AERIS_BLE_SERVICE_UUID = "4fafc201-1fb5-459e-8fcc-c5c9c331914b";
export const AERIS_BLE_SERIAL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a8";
export const AERIS_BLE_WIFI_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a9";
export const AERIS_BLE_STATUS_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26aa";

interface BleCharacteristicLike {
  readValue(): Promise<DataView>;
  writeValue(value: BufferSource): Promise<void>;
  writeValueWithResponse?: (value: BufferSource) => Promise<void>;
  startNotifications(): Promise<BleCharacteristicLike>;
  addEventListener(
    type: string,
    listener: (event: Event) => void,
  ): void;
  removeEventListener(
    type: string,
    listener: (event: Event) => void,
  ): void;
  value?: DataView;
}

interface BleServiceLike {
  getCharacteristic(uuid: string): Promise<BleCharacteristicLike>;
}

interface BleServerLike {
  connected: boolean;
  connect(): Promise<BleServerLike>;
  disconnect(): void;
  getPrimaryService(uuid: string): Promise<BleServiceLike>;
}

export interface BleDeviceHandle {
  name?: string;
  gatt?: BleServerLike;
}

interface NavigatorBluetooth {
  requestDevice(options: {
    filters?: Array<{ namePrefix?: string; services?: string[] }>;
    acceptAllDevices?: boolean;
    optionalServices?: string[];
  }): Promise<BleDeviceHandle>;
  getDevices?: () => Promise<BleDeviceHandle[]>;
}

export interface DiscoveredAerisDevice {
  device: BleDeviceHandle;
  serialNumber: string;
  bleName: string;
}

export function isWebBluetoothSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    "bluetooth" in navigator &&
    typeof (navigator as unknown as { bluetooth?: NavigatorBluetooth })
      .bluetooth?.requestDevice === "function"
  );
}

const decodeText = (view: DataView | undefined): string => {
  if (!view) return "";
  return new TextDecoder()
    .decode(
      view.buffer.slice(view.byteOffset, view.byteOffset + view.byteLength),
    )
    .trim();
};

const sleep = (ms: number) =>
  new Promise<void>((resolve) => {
    setTimeout(resolve, ms);
  });

async function connectAndGetService(
  device: BleDeviceHandle,
): Promise<BleServiceLike> {
  if (!device.gatt) {
    throw new Error("Could not connect to this Bluetooth device.");
  }
  let lastError: unknown;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const server =
        attempt === 0 && device.gatt.connected
          ? device.gatt
          : await device.gatt.connect();
      return await server.getPrimaryService(AERIS_BLE_SERVICE_UUID);
    } catch (err) {
      lastError = err;
      try {
        if (device.gatt.connected) {
          device.gatt.disconnect();
        }
      } catch {
        // Ignore transient disconnect errors before retry
      }
      if (attempt < 2) {
        await sleep(250);
      }
    }
  }
  throw lastError instanceof Error
    ? lastError
    : new Error("Bluetooth GATT connection failed.");
}

async function readPurifierSerial(
  device: BleDeviceHandle,
  existingService?: BleServiceLike,
): Promise<string> {
  try {
    const service = existingService ?? (await connectAndGetService(device));
    try {
      const serialChar = await service.getCharacteristic(AERIS_BLE_SERIAL_UUID);
      const serialValue = await serialChar.readValue();
      const serial = decodeText(serialValue).toUpperCase();
      if (serial) return serial;
    } catch {
      // Fall back to status characteristic below
    }
    try {
      const statusChar = await service.getCharacteristic(AERIS_BLE_STATUS_UUID);
      const statusValue = await statusChar.readValue();
      const statusText = decodeText(statusValue);
      if (statusText.includes("|")) {
        const parts = statusText.split("|");
        const candidate = (parts[1] ?? "").trim().toUpperCase();
        if (/^AERIS-[A-F0-9]{8,12}$/.test(candidate)) {
          return candidate;
        }
      }
    } catch {
      // Ignore if status characteristic cannot be read yet
    }
  } catch {
    // Device may still be completing OS pairing
  }
  return "";
}

export async function getKnownAerisDevices(): Promise<DiscoveredAerisDevice[]> {
  if (!isWebBluetoothSupported()) return [];
  const bluetooth = (navigator as unknown as { bluetooth: NavigatorBluetooth })
    .bluetooth;
  if (typeof bluetooth.getDevices !== "function") return [];
  try {
    const devices = await bluetooth.getDevices();
    const candidateDevices = devices.filter(
      (d) =>
        !d.name ||
        d.name.startsWith("Aeris-") ||
        d.name.startsWith("OxyNest-"),
    );
    const results: DiscoveredAerisDevice[] = [];
    for (const device of candidateDevices) {
      if (!device.gatt) continue;
      try {
        const service = await connectAndGetService(device);
        const serialNumber = await readPurifierSerial(device, service);
        if (serialNumber || device.name) {
          results.push({
            device,
            serialNumber,
            bleName: device.name || serialNumber || "OxyNest Purifier",
          });
        }
      } catch {
        // Device may be out of range right now
      }
    }
    return results;
  } catch {
    return [];
  }
}

export async function discoverAerisOverBluetooth(
  acceptAll = false,
): Promise<DiscoveredAerisDevice> {
  if (!isWebBluetoothSupported()) {
    throw new Error(
      "Web Bluetooth is not supported in this browser (iOS Safari/Chrome and Firefox block Web Bluetooth). Use Chrome on Android/Desktop, or switch to Manual S/N entry.",
    );
  }
  const bluetooth = (navigator as unknown as { bluetooth: NavigatorBluetooth })
    .bluetooth;

  let device: BleDeviceHandle;
  try {
    device = await bluetooth.requestDevice(
      acceptAll
        ? {
            acceptAllDevices: true,
            optionalServices: [AERIS_BLE_SERVICE_UUID],
          }
        : {
            filters: [
              { namePrefix: "Aeris-" },
              { namePrefix: "OxyNest-" },
              { services: [AERIS_BLE_SERVICE_UUID] },
            ],
            optionalServices: [AERIS_BLE_SERVICE_UUID],
          },
    );
  } catch (err) {
    const name = err instanceof Error ? err.name : "";
    const msg = err instanceof Error ? err.message : "";
    if (name === "NotAllowedError" || name === "SecurityError") {
      throw new Error(
        "Bluetooth permission was blocked by your phone/browser. Enable Bluetooth and Nearby Devices (Location) permission for Chrome, then tap Scan again.",
      );
    }
    if (name === "NotFoundError") {
      throw new Error(
        msg.toLowerCase().includes("cancel")
          ? "Bluetooth scan cancelled."
          : "No OxyNest purifier found nearby. Make sure the purifier is in BLE pairing mode, or try 'Show all Bluetooth devices'.",
      );
    }
    throw err;
  }

  if (!device.gatt) {
    throw new Error("Could not connect to this Bluetooth device.");
  }

  let serialNumber = "";
  try {
    const service = await connectAndGetService(device);
    serialNumber = await readPurifierSerial(device, service);
  } catch {
    // Keep the chosen BLE device handle so Wi-Fi credentials can still be sent
  }

  return {
    device,
    serialNumber,
    bleName: device.name || serialNumber || "OxyNest Purifier",
  };
}

export async function provisionWifiOverBluetooth(
  device: BleDeviceHandle,
  ssid: string,
  password: string,
  onStatus?: (status: string) => void,
): Promise<{ serialNumber: string; ip?: string }> {
  if (!device.gatt) {
    throw new Error("Bluetooth connection is unavailable. Please scan again.");
  }

  const service = await connectAndGetService(device);
  const wifiChar = await service.getCharacteristic(AERIS_BLE_WIFI_UUID);
  const statusChar = await service.getCharacteristic(AERIS_BLE_STATUS_UUID);

  try {
    await statusChar.startNotifications();
  } catch {
    // Fallback read polling below still tracks connection completion
  }

  return await new Promise<{ serialNumber: string; ip?: string }>(
    (resolve, reject) => {
      let settled = false;

      const cleanup = () => {
        clearTimeout(timeout);
        clearInterval(pollTimer);
        statusChar.removeEventListener("characteristicvaluechanged", onNotify);
      };

      const handleStatusMessage = (msg: string) => {
        if (!msg || settled) return;
        onStatus?.(msg);

        if (msg.startsWith("CONNECTED|")) {
          settled = true;
          cleanup();
          const [, serialNumber = "", ip] = msg.split("|");
          resolve({ serialNumber: serialNumber.trim().toUpperCase(), ip });
        } else if (msg === "FAILED") {
          settled = true;
          cleanup();
          reject(
            new Error(
              "Could not connect your purifier to Wi-Fi. Please check your 2.4 GHz Wi-Fi name and password.",
            ),
          );
        }
      };

      const timeout = setTimeout(() => {
        if (settled) return;
        settled = true;
        cleanup();
        reject(
          new Error(
            "Your purifier took too long to connect to Wi-Fi. Please check your 2.4 GHz Wi-Fi name and password.",
          ),
        );
      }, 25000);

      const onNotify = (event: Event) => {
        const target = event.target as unknown as BleCharacteristicLike | null;
        handleStatusMessage(decodeText(target?.value));
      };

      const pollTimer = setInterval(() => {
        if (settled) return;
        void statusChar
          .readValue()
          .then((view) => handleStatusMessage(decodeText(view)))
          .catch(() => {
            // Ignore transient BLE reads while 2.4 GHz Wi-Fi radio associates
          });
      }, 1200);

      statusChar.addEventListener("characteristicvaluechanged", onNotify);

      const payload = new TextEncoder().encode(`${ssid.trim()}\n${password}`);
      const writePromise =
        typeof wifiChar.writeValueWithResponse === "function"
          ? wifiChar.writeValueWithResponse(payload)
          : wifiChar.writeValue(payload);

      writePromise.catch((err: unknown) => {
        if (settled) return;
        settled = true;
        cleanup();
        reject(err instanceof Error ? err : new Error(String(err)));
      });
    },
  );
}
