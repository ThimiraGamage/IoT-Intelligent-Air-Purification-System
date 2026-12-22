"""Download /devices/{id}/history from the Firebase RTDB into data/history.csv."""
import csv
import os
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "history.csv"

FIELDS = [
    "deviceId", "key", "updatedAt", "uptimeMs",
    "pm1", "pm25", "pm4", "pm10", "typicalParticleSize",
    "temperature", "humidity", "tvoc", "tvocUgM3", "vocIndex", "nox", "noxIndex",
    "srawVoc", "srawNox",
    "rhActive", "growthFactor", "correctedPm25", "correctedPm10",
    "mode", "fanSpeed", "fanDutyPct", "fanRpm", "power", "uv",
]


def load_env():
    env = {}
    path = HERE / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("FIREBASE_")})
    return env


def get(base, path, token=None, **params):
    if token:
        params["auth"] = token
    r = requests.get(f"{base}{path}.json", params=params, timeout=60)
    if r.status_code == 401 or "Permission denied" in r.text:
        sys.exit(f"Permission denied reading {path}. Set FIREBASE_AUTH_TOKEN in presentation/.env.")
    r.raise_for_status()
    return r.json()


def flatten(device_id, key, rec):
    s = rec.get("sensors", {}) or {}
    hc = rec.get("humidityCorrection", {}) or {}
    c = rec.get("control", {}) or {}
    row = {"deviceId": device_id, "key": key,
           "updatedAt": rec.get("updatedAt"), "uptimeMs": rec.get("uptimeMs")}
    for f in ["pm1", "pm25", "pm4", "pm10", "typicalParticleSize", "temperature", "humidity",
              "tvoc", "tvocUgM3", "vocIndex", "nox", "noxIndex", "srawVoc", "srawNox"]:
        row[f] = s.get(f)
    row.update(rhActive=hc.get("active"), growthFactor=hc.get("growthFactor"),
               correctedPm25=hc.get("correctedPm25"), correctedPm10=hc.get("correctedPm10"),
               mode=c.get("mode"), fanSpeed=c.get("fanSpeed"), fanDutyPct=c.get("fanDutyPct"),
               fanRpm=c.get("fanRpm"), power=c.get("power"), uv=c.get("uv"))
    return row


def main():
    env = load_env()
    base = env["FIREBASE_DATABASE_URL"].rstrip("/")
    token = env.get("FIREBASE_AUTH_TOKEN")
    devices = get(base, "/devices", token, shallow="true") or {}
    rows = []
    for device_id in sorted(devices):
        history = get(base, f"/devices/{device_id}/history", token) or {}
        for key, rec in history.items():
            if isinstance(rec, dict):
                rows.append(flatten(device_id, key, rec))
        print(f"{device_id}: {len(history)} records")
    rows.sort(key=lambda r: (r["deviceId"], r["updatedAt"] or ""))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
