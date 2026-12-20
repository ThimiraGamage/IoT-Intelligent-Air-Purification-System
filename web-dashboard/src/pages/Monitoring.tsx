import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Activity, Beaker, ChevronDown, Radio, WifiOff } from "lucide-react";
import { useApp } from "../hooks/useApp";
import SensorCard from "../components/SensorCard";
import AqiRing from "../components/AqiRing";
import TrendChart from "../components/TrendChart";
export default function Monitoring() {
  const navigate = useNavigate();
  const app = useApp();
  const [experimental, setExperimental] = useState(false);
  const stale = !app.device.online || app.connection !== "connected";
  const isLive = app.telemetrySource === "live";
  const availableReadings = app.readings.filter((r) => r.available);
  const unavailableReadings = app.readings.filter((r) => !r.available);
  const primaryReadings =
    availableReadings.length > 0 ? availableReadings : app.readings;
  return (
    <div>
      <div className="page-heading">
        <div>
          <span className="eyebrow">A CLEARER PICTURE</span>
          <h1>Your air, in real time.</h1>
          <p>Small details. A deeper understanding of your space.</p>
        </div>
        {!/^AERIS-[A-F0-9]{8,12}$/.test(app.device.id) && (
          <button className="button secondary" onClick={app.simulateConnection}>
            {app.connection === "connected" ? (
              <WifiOff size={16} />
            ) : (
              <Radio size={16} />
            )}{" "}
            {app.connection === "connected"
              ? "Simulate disconnection"
              : "Restore connection"}
          </button>
        )}
      </div>
      <div className="monitor-summary card">
        <AqiRing
          value={app.aqi}
          compact
          calibrating={Boolean(app.calibrating && !stale)}
          unavailable={stale || app.history.length === 0}
        />
        <div>
          <span className={`badge ${app.calibrating && !stale ? "amber" : "green"}`}>
            {stale
              ? "Last known reading"
              : app.calibrating
                ? `Calibrating sensor${app.calibrationRemainingSec ? ` (${app.calibrationRemainingSec}s)` : "…"}`
                : isLive
                  ? "Purifier is online"
                  : "Preview mode"}
          </span>
          {app.calibrating && !stale && (
            <p className="muted" style={{ marginTop: "0.4rem", fontSize: "0.875rem" }}>
              Your purifier is running its automatic particulate sensor fan
              cleaning and baseline calibration. Live readings will appear
              shortly.
            </p>
          )}
          {app.humidityCorrection?.active && !app.calibrating && !stale && (
            <span
              className={`badge ${app.humidityCorrection.highSwelling ? "amber" : "green"}`}
              style={{ marginLeft: "0.5rem" }}
            >
              {app.humidityCorrection.highSwelling
                ? "High Humidity Aerosol Swelling"
                : `RH-Corrected (${app.humidityCorrection.growthFactor.toFixed(2)}×)`}
            </span>
          )}
          <h2>A little insight into every breath.</h2>
          <p>
            {availableReadings.length} active sensor
            {availableReadings.length === 1 ? "" : "s"} reported from{" "}
            {app.device.name} in your {app.device.room.toLowerCase()}
            {isLive ? " from your device history." : " (preview)."}
          </p>
          {app.calibrating && !stale && (
            <p className="muted" style={{ marginTop: "0.4rem", fontSize: "0.875rem" }}>
              Your purifier is running its automatic particulate sensor fan
              cleaning and baseline calibration. Live readings will appear
              shortly.
            </p>
          )}
          {app.humidityCorrection?.active && !app.calibrating && !stale && (
            <p className="muted" style={{ marginTop: "0.4rem", fontSize: "0.875rem" }}>
              Dynamic κ-Köhler humidity correction active (growth factor{" "}
              {app.humidityCorrection.growthFactor.toFixed(2)}×). Corrected PM2.5:{" "}
              <strong>{app.humidityCorrection.correctedPm25.toFixed(2)} µg/m³</strong>{" "}
              — Auto fan speed adjusts without false moisture spikes.
            </p>
          )}
          <div className="monitor-meta">
            <span>
              <Activity size={14} />
              {isLive ? "Real-time (1s)" : "Every 5 seconds"}
            </span>
            <span>
              Updated {new Date(app.lastUpdated).toLocaleTimeString()}
            </span>
          </div>
        </div>
      </div>
      <div className="sensor-grid monitor-sensor-grid">
        {primaryReadings.map((reading) => (
          <SensorCard
            key={reading.key}
            reading={reading}
            detailed
            stale={stale}
            live={isLive}
          />
        ))}
      </div>
      {unavailableReadings.length > 0 && availableReadings.length > 0 && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <div className="card-header">
            <div>
              <h2>Sensors not connected</h2>
              <p>
                These sensors are not attached to your purifier yet.
              </p>
            </div>
            <span className="badge amber">
              {unavailableReadings.length} unavailable
            </span>
          </div>
          <div className="sensor-grid monitor-sensor-grid">
            {unavailableReadings.map((reading) => (
              <SensorCard
                key={reading.key}
                reading={reading}
                detailed
                stale={stale}
                live={isLive}
              />
            ))}
          </div>
        </section>
      )}
      <section
        className="card monitoring-chart"
        role="button"
        tabIndex={0}
        title="Click to view air quality history"
        style={{ cursor: "pointer" }}
        onClick={() => navigate("/analytics?metric=pm25")}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            navigate("/analytics?metric=pm25");
          }
        }}
      >
        <div className="card-header">
          <div>
            <h2>The last two hours</h2>
            <p>Indoor particulate index over the last two hours. Click to view full history.</p>
          </div>
          <span className="badge green">AQI</span>
        </div>
        <TrendChart
          data={app.history.filter(
            (p) =>
              Date.parse(p.timestamp) >
              Date.parse(app.lastUpdated) - 2 * 3600000,
          )}
          height={260}
        />
      </section>
      <section className="card experimental-section">
        <button
          className="experimental-toggle"
          onClick={() => setExperimental(!experimental)}
          aria-expanded={experimental}
        >
          <Beaker size={23} />
          <div>
            <h2>A little further, through research.</h2>
            <p>Experimental sensing · Not available in this prototype</p>
          </div>
          <ChevronDown className={experimental ? "rotate" : ""} size={20} />
        </button>
        {experimental && (
          <div className="experimental-content">
            <p>
              Individual chemical measurements require dedicated, suitable
              sensors and validation. A total VOC sensor cannot identify
              benzene, toluene, LPG, or other individual hazardous substances.
            </p>
            <div className="grid-3">
              {["Benzene", "Toluene", "LPG / other gases"].map((label) => (
                <div className="experimental-sensor" key={label}>
                  <span>{label}</span>
                  <strong>—</strong>
                  <span className="badge amber">
                    Research stage · Unavailable
                  </span>
                </div>
              ))}
            </div>
            <p className="muted">
              This prototype is not a certified gas alarm, fire alarm, or
              medical-grade safety device.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
