import { afterEach, describe, expect, it, vi } from "vitest";
import {
  AERIS_BLE_SERIAL_UUID,
  AERIS_BLE_SERVICE_UUID,
  AERIS_BLE_STATUS_UUID,
  AERIS_BLE_WIFI_UUID,
  discoverAerisOverBluetooth,
  provisionWifiOverBluetooth,
  type BleDeviceHandle,
} from "./ble";

const encode = (text: string): DataView => {
  const bytes = new TextEncoder().encode(text);
  return new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
};

describe("Web Bluetooth provisioning resilience", () => {
  const originalBluetooth = (navigator as unknown as { bluetooth?: unknown })
    .bluetooth;

  afterEach(() => {
    vi.useRealTimers();
    Object.defineProperty(navigator, "bluetooth", {
      value: originalBluetooth,
      configurable: true,
      writable: true,
    });
  });

  it("keeps the connected BLE device handle even if initial serial GATT read fails", async () => {
    const mockDevice: BleDeviceHandle = {
      name: "Aeris-BFB4",
      gatt: {
        connected: false,
        connect: vi.fn().mockRejectedValue(new Error("Transient GATT busy")),
        disconnect: vi.fn(),
        getPrimaryService: vi.fn(),
      },
    };

    Object.defineProperty(navigator, "bluetooth", {
      value: {
        requestDevice: vi.fn().mockResolvedValue(mockDevice),
      },
      configurable: true,
      writable: true,
    });

    const found = await discoverAerisOverBluetooth();
    expect(found.device).toBe(mockDevice);
    expect(found.bleName).toBe("Aeris-BFB4");
    expect(found.serialNumber).toBe("");
  });

  it("falls back to reading serial number from the BLE status characteristic", async () => {
    const getCharacteristic = vi.fn().mockImplementation((uuid: string) => {
      if (uuid === AERIS_BLE_SERIAL_UUID) {
        return Promise.resolve({
          readValue: vi.fn().mockRejectedValue(new Error("Read failed")),
        });
      }
      if (uuid === AERIS_BLE_STATUS_UUID) {
        return Promise.resolve({
          readValue: vi.fn().mockResolvedValue(encode("READY|AERIS-840511E9BFB4")),
        });
      }
      throw new Error(`Unexpected characteristic ${uuid}`);
    });

    const mockDevice: BleDeviceHandle = {
      name: "Aeris-BFB4",
      gatt: {
        connected: true,
        connect: vi.fn(),
        disconnect: vi.fn(),
        getPrimaryService: vi.fn().mockImplementation((uuid: string) => {
          expect(uuid).toBe(AERIS_BLE_SERVICE_UUID);
          return Promise.resolve({ getCharacteristic });
        }),
      },
    };

    Object.defineProperty(navigator, "bluetooth", {
      value: {
        requestDevice: vi.fn().mockResolvedValue(mockDevice),
      },
      configurable: true,
      writable: true,
    });

    const found = await discoverAerisOverBluetooth();
    expect(found.serialNumber).toBe("AERIS-840511E9BFB4");
  });

  it("writes compact Wi-Fi credentials and resolves via status polling if BLE notify drops", async () => {
    vi.useFakeTimers();
    let writtenPayload = "";
    let statusReads = 0;

    const wifiChar = {
      readValue: vi.fn(),
      writeValue: vi.fn(),
      writeValueWithResponse: vi.fn().mockImplementation((buf: BufferSource) => {
        const view =
          buf instanceof ArrayBuffer
            ? new Uint8Array(buf)
            : new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
        writtenPayload = new TextDecoder().decode(view);
        return Promise.resolve();
      }),
      startNotifications: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    };

    const statusChar = {
      readValue: vi.fn().mockImplementation(() => {
        statusReads++;
        return Promise.resolve(
          encode(
            statusReads >= 2
              ? "CONNECTED|AERIS-840511E9BFB4|192.168.1.45"
              : "CONNECTING",
          ),
        );
      }),
      writeValue: vi.fn(),
      startNotifications: vi.fn().mockResolvedValue(undefined),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    };

    const server = {
      connected: true,
      connect: vi.fn(),
      disconnect: vi.fn(),
      getPrimaryService: vi.fn().mockResolvedValue({
        getCharacteristic: vi.fn().mockImplementation((uuid: string) => {
          if (uuid === AERIS_BLE_WIFI_UUID) return Promise.resolve(wifiChar);
          if (uuid === AERIS_BLE_STATUS_UUID) return Promise.resolve(statusChar);
          throw new Error(`Unexpected UUID ${uuid}`);
        }),
      }),
    };

    const promise = provisionWifiOverBluetooth(
      { name: "Aeris-BFB4", gatt: server },
      "HomeWiFi_2.4G",
      "SecretPass!123",
    );

    await vi.advanceTimersByTimeAsync(2500);
    const result = await promise;
    expect(writtenPayload).toBe("HomeWiFi_2.4G\nSecretPass!123");
    expect(result).toEqual({
      serialNumber: "AERIS-840511E9BFB4",
      ip: "192.168.1.45",
    });
  });
});
