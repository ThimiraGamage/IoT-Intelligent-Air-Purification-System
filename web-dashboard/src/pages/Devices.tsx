import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bluetooth,
  Plus,
  Wifi,
  WifiOff,
  Radio,
  CheckCircle2,
  Pencil,
  X,
  House,
  Cpu,
  Clock3,
  Trash2,
} from "lucide-react";
import type { User } from "firebase/auth";
import { useApp } from "../hooks/useApp";
import {
  discoverAerisOverBluetooth,
  getKnownAerisDevices,
  isWebBluetoothSupported,
  provisionWifiOverBluetooth,
  type BleDeviceHandle,
  type DiscoveredAerisDevice,
} from "../services/ble";
import {
  checkDeviceBinding,
  claimDeviceInRtdb,
  isFirebaseConfigured,
  subscribeAuthState,
} from "../services/firebase";
import { Heading } from "./ManagementUI";

export default function Devices() {
  const navigate = useNavigate();
  const {
    devices,
    device,
    selectDevice,
    addDevice,
    removeDevice,
    updateDevice,
    simulateConnection,
    connection,
    notify,
  } = useApp();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [name, setName] = useState("OxyNest One");
  const [room, setRoom] = useState("Bedroom");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [bleDevice, setBleDevice] = useState<BleDeviceHandle | null>(null);
  const [discoveredList, setDiscoveredList] = useState<DiscoveredAerisDevice[]>([]);
  const [setupMode, setSetupMode] = useState<"auto" | "manual">("auto");
  const [bleStatus, setBleStatus] = useState("");
  const [bleBusy, setBleBusy] = useState(false);
  const [savedSsid, setSavedSsid] = useState(() => {
    try {
      return localStorage.getItem("aeris-last-wifi-ssid") || "";
    } catch {
      return "";
    }
  });
  const [wifiSsid, setWifiSsid] = useState(() => {
    try {
      return localStorage.getItem("aeris-last-wifi-ssid") || "";
    } catch {
      return "";
    }
  });
  const [wifiPass, setWifiPass] = useState("");
  const [showWifiPass, setShowWifiPass] = useState(false);
  const [useDifferentWifi, setUseDifferentWifi] = useState(false);
  const [wifiProvisioned, setWifiProvisioned] = useState(false);
  const [currentUser, setCurrentUser] = useState<User | null>(null);

  useEffect(() => subscribeAuthState(setCurrentUser), []);

  useEffect(() => {
    if (!adding || editing || setupMode !== "auto" || !isWebBluetoothSupported()) {
      return;
    }
    let cancelled = false;
    void getKnownAerisDevices().then((found) => {
      if (cancelled) return;
      setDiscoveredList(found);
      if (found.length > 0) {
        const primary = found[0];
        setBleDevice((prev) => prev ?? primary.device);
        if (primary.serialNumber) {
          setCode((prev) => prev || primary.serialNumber);
        }
        setBleStatus(
          `Bluetooth connected to ${primary.bleName}${primary.serialNumber ? ` (${primary.serialNumber})` : ""}. Enter your 2.4 GHz Wi-Fi credentials below.`,
        );
      } else {
        setBleStatus(
          "Click Scan for purifiers to connect via Bluetooth, then enter your 2.4 GHz Wi-Fi credentials below.",
        );
      }
    });
    return () => {
      cancelled = true;
    };
  }, [adding, editing, setupMode]);

  async function selectDiscoveredDevice(found: DiscoveredAerisDevice) {
    setError("");
    setBleDevice(found.device);
    if (found.serialNumber) {
      setCode(found.serialNumber);
    }
    setWifiProvisioned(false);
    setBleStatus(
      `Bluetooth connected to ${found.bleName}${found.serialNumber ? ` (${found.serialNumber})` : ""}. Enter your 2.4 GHz Wi-Fi credentials below.`,
    );
    notify(`Connected to ${found.serialNumber || found.bleName}`);

    if (isFirebaseConfigured && currentUser && found.serialNumber) {
      try {
        const binding = await checkDeviceBinding(
          found.serialNumber,
          currentUser.uid,
        );
        if (binding.bound && !binding.ownedByCurrentUser) {
          setError(
            `Purifier ${found.serialNumber} is currently bound to another account${binding.ownerEmail ? ` (${binding.ownerEmail})` : ""}. You can still configure Wi-Fi, or unbind it from the previous account before registering.`,
          );
        }
      } catch {
        // Never block local BLE Wi-Fi provisioning on cloud check errors
      }
    }
  }

  async function scanBluetooth() {
    setError("");
    setBleBusy(true);
    setBleStatus("Scanning for nearby OxyNest purifiers via Bluetooth...");
    try {
      const found = await discoverAerisOverBluetooth();
      setDiscoveredList((prev) => {
        const key = found.serialNumber || found.bleName;
        return prev.some((d) => (d.serialNumber || d.bleName) === key)
          ? prev.map((d) => ((d.serialNumber || d.bleName) === key ? found : d))
          : [found, ...prev];
      });
      await selectDiscoveredDevice(found);
    } catch (err) {
      setBleStatus("");
      setError(
        err instanceof Error ? err.message : "Bluetooth discovery failed.",
      );
    } finally {
      setBleBusy(false);
    }
  }

  async function sendWifiViaBluetooth() {
    if (!wifiSsid.trim()) {
      setError("Enter your 2.4 GHz Wi-Fi network name (SSID).");
      return;
    }
    setError("");
    setBleBusy(true);
    try {
      let targetDevice = bleDevice ?? discoveredList[0]?.device ?? null;
      if (!targetDevice) {
        setBleStatus("Select your OxyNest purifier in the Bluetooth prompt...");
        const found = await discoverAerisOverBluetooth();
        setDiscoveredList((prev) => {
          const key = found.serialNumber || found.bleName;
          return prev.some((d) => (d.serialNumber || d.bleName) === key)
            ? prev.map((d) =>
                (d.serialNumber || d.bleName) === key ? found : d,
              )
            : [found, ...prev];
        });
        setBleDevice(found.device);
        if (found.serialNumber) setCode(found.serialNumber);
        targetDevice = found.device;
      }
      setBleStatus("Sending Wi-Fi credentials & connecting purifier to Wi-Fi...");
      const res = await provisionWifiOverBluetooth(
        targetDevice,
        wifiSsid,
        wifiPass,
        (status) => {
          if (status === "CONNECTING")
            setBleStatus("Purifier is connecting to Wi-Fi...");
          else if (status.startsWith("CONNECTED|"))
            setBleStatus("Purifier connected to Wi-Fi!");
        },
      );
      setWifiProvisioned(true);
      setWifiPass("");
      const trimmedSsid = wifiSsid.trim();
      setSavedSsid(trimmedSsid);
      setUseDifferentWifi(false);
      try {
        localStorage.setItem("aeris-last-wifi-ssid", trimmedSsid);
      } catch {
        /* ignore storage errors */
      }
      if (res.serialNumber) setCode(res.serialNumber);
      setBleStatus(
        "Wi-Fi connected! Click Register device below to finish setup.",
      );
      notify("Purifier connected to Wi-Fi");
    } catch (err) {
      setBleStatus("");
      setError(
        err instanceof Error
          ? err.message
          : "Failed to provision Wi-Fi over Bluetooth.",
      );
    } finally {
      setBleBusy(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || !room.trim()) {
      setError("Give your purifier a name and a room.");
      return;
    }
    const trimmedCode = code.trim();
    const isEspSerial = /^AERIS-[A-F0-9]{8,12}$/i.test(trimmedCode);
    if (!editing && !isEspSerial) {
      setError(
        "Scan via Bluetooth or enter your purifier's Serial Number (e.g. AERIS-3C61051AB2C4).",
      );
      return;
    }
    if (editing)
      updateDevice(editing, { name: name.trim(), room: room.trim() });
    else {
      const serial = trimmedCode.toUpperCase();
      if (isFirebaseConfigured) {
        if (!currentUser) {
          setError("Sign in to your OxyNest account to bind a purifier.");
          return;
        }
        try {
          const claim = await claimDeviceInRtdb(
            currentUser.uid,
            currentUser.email || "",
            {
              id: serial,
              name: name.trim(),
              room: room.trim(),
              serialNumber: serial,
            },
          );
          if (!claim.ok) {
            setError(claim.reason);
            return;
          }
        } catch (err) {
          setError(
            err instanceof Error
              ? err.message
              : "Could not verify this purifier right now. Please try again.",
          );
          return;
        }
      }
      addDevice(name.trim(), room.trim(), serial);
    }
    setAdding(false);
    setEditing(null);
    setBleDevice(null);
    setBleStatus("");
    setWifiProvisioned(false);
    setError("");
    notify(editing ? "Device details saved" : "Purifier connected");
  }
  return (
    <div className="manage-stack">
      <Heading
        eyebrow="A LITTLE FRESH AIR, EVERYWHERE"
        title="Meet your devices."
        description="One calm place for every purifier in your home."
        action={
          <button
            className="button primary"
            onClick={() => {
              setAdding(!adding);
              setEditing(null);
              setSetupMode("auto");
              setWifiProvisioned(false);
              setName("OxyNest One");
              setRoom("Bedroom");
              setCode("");
              setError("");
            }}
          >
            <Plus size={17} />
            Add device
          </button>
        }
      />
      {(adding || editing) && (
        <section className="card manage-pad">
          <div className="card-header">
            <div>
              <p className="eyebrow">
                {editing ? "MAKE IT YOURS" : "ADD PURIFIER"}
              </p>
              <h2>{editing ? "Device details" : "Welcome another OxyNest"}</h2>
            </div>
            <button
              className="manage-icon-button"
              aria-label="Close device form"
              onClick={() => {
                setAdding(false);
                setEditing(null);
              }}
            >
              <X size={19} />
            </button>
          </div>
          <form className="manage-form" onSubmit={submit}>
            <div className="manage-form-grid">
              <label>
                Device name
                <input
                  required
                  maxLength={40}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <label>
                Room
                <input
                  required
                  maxLength={40}
                  value={room}
                  onChange={(event) => setRoom(event.target.value)}
                  list="room-options"
                />
                <datalist id="room-options">
                  <option>Living room</option>
                  <option>Bedroom</option>
                  <option>Home office</option>
                  <option>Nursery</option>
                  <option>Study</option>
                </datalist>
              </label>
            </div>
            {!editing && (
              <>
                <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
                  <button
                    type="button"
                    className={`button small ${setupMode === "auto" ? "primary" : "secondary"}`}
                    onClick={() => {
                      setSetupMode("auto");
                      setError("");
                    }}
                  >
                    <Bluetooth size={15} />
                    Auto-discover
                  </button>
                  <button
                    type="button"
                    className={`button small ${setupMode === "manual" ? "primary" : "secondary"}`}
                    onClick={() => {
                      setSetupMode("manual");
                      setError("");
                    }}
                  >
                    Manual S/N entry
                  </button>
                </div>

                {setupMode === "auto" && (
                  <div
                    className="card"
                    style={{
                      padding: "1rem",
                      marginBottom: "0.75rem",
                      borderStyle: "dashed",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "0.75rem",
                        flexWrap: "wrap",
                      }}
                    >
                      <div>
                        <strong>1. Available purifiers</strong>
                        <p className="manage-field-note" style={{ margin: 0 }}>
                          {isWebBluetoothSupported()
                            ? "Select an available purifier below or scan for a new one."
                            : "Bluetooth setup works in Chrome or Edge. Use Manual S/N entry if unsupported."}
                        </p>
                      </div>
                      <button
                        type="button"
                        className="button secondary"
                        disabled={bleBusy || !isWebBluetoothSupported()}
                        onClick={scanBluetooth}
                      >
                        <Bluetooth size={16} />
                        {bleBusy ? "Scanning..." : "Scan for purifiers"}
                      </button>
                    </div>

                    {bleStatus && (
                      <p
                        className="manage-field-note"
                        style={{ marginTop: "0.6rem", fontWeight: 600 }}
                      >
                        {bleStatus}
                      </p>
                    )}

                    {discoveredList.length > 0 && (
                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          gap: "0.5rem",
                          marginTop: "0.65rem",
                        }}
                      >
                        {discoveredList.map((item) => {
                          const itemKey = item.serialNumber || item.bleName;
                          const isSelected =
                            bleDevice === item.device ||
                            (Boolean(item.serialNumber) &&
                              code === item.serialNumber);
                          return (
                            <button
                              key={itemKey}
                              type="button"
                              className={`button small ${isSelected ? "primary" : "secondary"}`}
                              onClick={() => void selectDiscoveredDevice(item)}
                            >
                              {item.bleName}
                              {item.serialNumber ? ` (${item.serialNumber})` : ""}
                            </button>
                          );
                        })}
                      </div>
                    )}

                    <div
                      style={{
                        marginTop: "0.95rem",
                        paddingTop: "0.85rem",
                        borderTop: "1px solid var(--border, #e5eae3)",
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: "0.5rem",
                          flexWrap: "wrap",
                          marginBottom: "0.5rem",
                        }}
                      >
                        <strong>2. 2.4 GHz Wi-Fi credentials</strong>
                        <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                          {wifiProvisioned ? (
                            <button
                              type="button"
                              className="button secondary small"
                              onClick={() => setWifiProvisioned(false)}
                            >
                              Change Wi-Fi
                            </button>
                          ) : (
                            savedSsid && (
                              <button
                                type="button"
                                className="button secondary small"
                                onClick={() => {
                                  const nextDiff = !useDifferentWifi;
                                  setUseDifferentWifi(nextDiff);
                                  setWifiSsid(nextDiff ? "" : savedSsid);
                                }}
                              >
                                {useDifferentWifi
                                  ? `Use saved Wi-Fi (${savedSsid})`
                                  : "Send different Wi-Fi"}
                              </button>
                            )
                          )}
                          <button
                            type="button"
                            className="button secondary small"
                            onClick={() => setSetupMode("manual")}
                          >
                            Switch to manual mode
                          </button>
                        </div>
                      </div>

                      {wifiProvisioned ? (
                        <p
                          className="manage-success"
                          role="status"
                          style={{ margin: "0.25rem 0 0" }}
                        >
                          <CheckCircle2
                            size={16}
                            style={{
                              display: "inline",
                              verticalAlign: "text-bottom",
                              marginRight: "0.35rem",
                            }}
                          />
                          Purifier is connected to <strong>{wifiSsid}</strong>! Click{" "}
                          <strong>Register device</strong> below to finish linking it
                          to your account.
                        </p>
                      ) : (
                        <>
                          <p className="manage-field-note" style={{ marginTop: 0 }}>
                            Enter your 2.4 GHz Wi-Fi network name and password below,
                            then send them over Bluetooth to your OxyNest purifier.
                          </p>
                          <div className="manage-form-grid">
                            <label>
                              2.4 GHz Wi-Fi SSID
                              <input
                                type="text"
                                placeholder="Your 2.4 GHz Wi-Fi network name"
                                value={wifiSsid}
                                onChange={(event) =>
                                  setWifiSsid(event.target.value)
                                }
                                autoComplete="off"
                              />
                            </label>
                            <label>
                              <span
                                style={{
                                  display: "flex",
                                  justifyContent: "space-between",
                                  alignItems: "center",
                                }}
                              >
                                <span>Wi-Fi Password</span>
                                <button
                                  type="button"
                                  style={{
                                    background: "none",
                                    border: 0,
                                    padding: 0,
                                    fontSize: "12px",
                                    color: "var(--green, #276448)",
                                    cursor: "pointer",
                                    fontWeight: 600,
                                  }}
                                  onClick={() => setShowWifiPass((v) => !v)}
                                >
                                  {showWifiPass ? "Hide" : "Show"}
                                </button>
                              </span>
                              <input
                                type={showWifiPass ? "text" : "password"}
                                placeholder="Wi-Fi password (leave blank if open)"
                                value={wifiPass}
                                onChange={(event) =>
                                  setWifiPass(event.target.value)
                                }
                                autoComplete="new-password"
                              />
                            </label>
                          </div>
                          <div style={{ marginTop: "0.75rem" }}>
                            <button
                              type="button"
                              className="button primary"
                              disabled={bleBusy || !isWebBluetoothSupported()}
                              onClick={sendWifiViaBluetooth}
                            >
                              <Wifi size={16} />
                              {bleBusy
                                ? "Sending Wi-Fi..."
                                : bleDevice || discoveredList.length > 0
                                  ? "Send Wi-Fi to Purifier"
                                  : "Connect Bluetooth & Send Wi-Fi"}
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  </div>
                )}

                <label>
                  Device Serial Number (S/N)
                  <input
                    required
                    placeholder="AERIS-XXXXXXXXXXXX"
                    value={code}
                    onChange={(event) => setCode(event.target.value)}
                    autoComplete="off"
                  />
                </label>
                <p className="manage-field-note">
                  {setupMode === "auto"
                    ? "Auto-filled when you select a purifier above."
                    : "Enter your purifier S/N manually (e.g. AERIS-3C61051AB2C4)."}
                </p>
              </>
            )}
            {error && (
              <p className="manage-error" role="alert">
                {error}
              </p>
            )}
            <div className="manage-actions">
              <button className="button primary" type="submit">
                {editing ? "Save device" : "Register device"}
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setAdding(false);
                  setEditing(null);
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}
      {devices.length === 0 && !adding && (
        <section className="card manage-pad" style={{ textAlign: "center" }}>
          <Cpu size={32} style={{ marginBottom: "0.5rem" }} />
          <h2>No purifiers connected to your account yet</h2>
          <p className="muted" style={{ maxWidth: 460, margin: "0.5rem auto 1rem" }}>
            Connect your OxyNest purifier using automatic Bluetooth discovery or
            enter its Serial Number (S/N) manually to unlock live readings and
            controls.
          </p>
          <button
            className="button primary"
            onClick={() => {
              setAdding(true);
              setEditing(null);
              setSetupMode("auto");
              setWifiProvisioned(false);
              setName("OxyNest One");
              setRoom("Living room");
              setCode("");
              setError("");
            }}
          >
            <Plus size={17} />
            Connect a purifier
          </button>
        </section>
      )}
      <div className="grid-2">
        {devices.map((item) => (
          <section
            className={`card manage-device ${device.id === item.id ? "is-selected" : ""}`}
            key={item.id}
          >
            <div className="manage-device-title">
              <span className={`badge ${item.online ? "green" : "amber"}`}>
                {item.online ? <Wifi size={13} /> : <WifiOff size={13} />}
                {item.online ? "Online" : "Offline"}
              </span>
              <div style={{ display: "flex", gap: "0.35rem" }}>
                <button
                  className="manage-icon-button"
                  aria-label={`Edit ${item.name}`}
                  onClick={() => {
                    setEditing(item.id);
                    setAdding(false);
                    setName(item.name);
                    setRoom(item.room);
                    setError("");
                  }}
                >
                  <Pencil size={17} />
                </button>
                <button
                  className="manage-icon-button"
                  aria-label={`Remove ${item.name}`}
                  title="Remove device"
                  onClick={() => {
                    if (editing === item.id) setEditing(null);
                    removeDevice(item.id);
                  }}
                >
                  <Trash2 size={17} />
                </button>
              </div>
            </div>
            <div className="manage-inline">
              <span className="manage-icon">
                <House size={25} />
              </span>
              <div>
                <h2>{item.name}</h2>
                <p className="muted">{item.room}</p>
              </div>
            </div>
            <div className="manage-meta">
              <span>
                <Cpu size={16} /> Firmware<strong>{item.firmware}</strong>
              </span>
              <span>
                <Clock3 size={16} /> Runtime
                <strong>
                  {Math.floor(item.operatingHours).toLocaleString()} hours
                </strong>
              </span>
              <span>
                Filter estimate<strong>{item.filterLife}% remaining</strong>
              </span>
            </div>
            <div className="manage-meta">
              <span>
                Device ID<strong className="manage-device-id">{item.id}</strong>
              </span>
              <span>
                Mode
                <strong style={{ textTransform: "capitalize" }}>
                  {item.mode}
                </strong>
              </span>
            </div>
            <button
              className={`button ${device.id === item.id ? "primary" : "secondary"}`}
              onClick={() => {
                selectDevice(item.id);
                notify(`${item.name} selected`);
                navigate("/");
              }}
            >
              {device.id === item.id ? (
                <>
                  <CheckCircle2 size={16} />
                  Open dashboard
                </>
              ) : (
                "Select & open"
              )}
            </button>
          </section>
        ))}
      </div>
      {!isFirebaseConfigured &&
        devices.length > 0 &&
        !/^AERIS-[A-F0-9]{8,12}$/.test(device.id) && (
        <section className="card manage-pad">
          <div className="manage-setting-row">
            <div className="manage-inline">
              <span className="manage-icon">
                <Radio size={23} />
              </span>
              <div>
                <strong>Try a connection interruption</strong>
                <p className="muted">
                  See offline states, stale readings, and automatic connection
                  recovery.
                </p>
              </div>
            </div>
            <button
              className="button secondary"
              disabled={connection === "reconnecting"}
              onClick={simulateConnection}
            >
              {connection === "reconnecting"
                ? "Reconnecting…"
                : "Simulate disconnection"}
            </button>
          </div>
          <p className="manage-caption">
            Devices shown here are saved to your account and show live readings
            from your device history.
          </p>
        </section>
      )}
    </div>
  );
}
