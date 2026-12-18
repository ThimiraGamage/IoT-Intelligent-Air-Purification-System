import { useNavigate } from "react-router-dom";
import { Area, AreaChart, ResponsiveContainer } from "recharts";
import {
  ArrowDownRight,
  ArrowUpRight,
  Droplets,
  Thermometer,
  Wind,
  Cloud,
  Activity,
  CircleDot,
  Flame,
} from "lucide-react";
import { useApp } from "../hooks/useApp";
import type { SensorReading } from "../types";
const icons = {
  pm1: Wind,
  pm25: Wind,
  pm10: Wind,
  tps: CircleDot,
  co2: Cloud,
  tvoc: Activity,
  nox: Flame,
  temperature: Thermometer,
  humidity: Droplets,
};
export default function SensorCard({
  reading,
  detailed = false,
  stale = false,
  live = false,
}: {
  reading: SensorReading;
  detailed?: boolean;
  stale?: boolean;
  live?: boolean;
}) {
  const navigate = useNavigate();
  const { settings, updateSettings, notify } = useApp();
  const rhCorrectionOn = settings.rhCorrectionEnabled !== false;
  const Icon = icons[reading.key];
  const openHistory = () => navigate(`/analytics?metric=${reading.key}`);
  return (
    <article
      className={`card sensor-card ${detailed ? "detailed" : ""}`}
      role="button"
      tabIndex={0}
      title={`View ${reading.label} history`}
      style={{ cursor: "pointer" }}
      onClick={openHistory}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openHistory();
        }
      }}
    >
      <div className="sensor-top">
        <span className="sensor-label">
          <Icon size={16} />
          {reading.label}
        </span>
        <span className={`sensor-state ${stale || reading.calibrating ? "amber" : ""}`}>
          {stale
            ? "Stale"
            : reading.calibrating
              ? "Calibrating"
              : !reading.available
                ? "Unavailable"
                : reading.corrected
                  ? `${reading.status} · RH-Corrected`
                  : reading.status}
        </span>
      </div>
      <div className="sensor-body">
        <div>
          <strong>
            {reading.available
              ? reading.unit === "idx"
                ? Math.round(reading.value).toString()
                : reading.value.toFixed(2)
              : "—"}
          </strong>
          <span>{reading.unit}</span>
        </div>
        <div className="sparkline" aria-hidden="true">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <AreaChart data={reading.history.map((value) => ({ value }))}>
              <Area
                type="monotone"
                dataKey="value"
                stroke="#719c80"
                strokeWidth={1.8}
                fill="#719c80"
                fillOpacity={0.07}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
      {(reading.key === "tvoc" || reading.key === "nox") && (
        <p
          style={{
            margin: "0.25rem 0 0",
            fontSize: "0.68rem",
            color: "var(--muted)",
            lineHeight: 1.3,
          }}
        >
          {reading.calibrating
            ? "Warming up gas sensor (10s)..."
            : reading.key === "tvoc"
              ? "WELL est. from SGP41 · < 500 µg/m³ target"
              : "1 = clean baseline · SGP41 relative index"}
        </p>
      )}
      <div className="sensor-bottom">
        <span className="sensor-trend">
          {reading.trend <= 0 ? (
            <ArrowDownRight size={13} />
          ) : (
            <ArrowUpRight size={13} />
          )}{" "}
          {Math.abs(reading.trend).toFixed(1)}% <span>vs. last hour</span>
        </span>
        {reading.key === "humidity" && (
          <button
            type="button"
            role="switch"
            aria-checked={rhCorrectionOn}
            aria-label="RH Correction"
            title={
              rhCorrectionOn
                ? "RH Correction is ON — click to turn OFF"
                : "RH Correction is OFF — click to turn ON"
            }
            className="sensor-rh-switch"
            onClick={(event) => {
              event.stopPropagation();
              const next = !rhCorrectionOn;
              updateSettings({ rhCorrectionEnabled: next });
              notify(
                next
                  ? "RH humidity correction turned ON"
                  : "RH humidity correction turned OFF",
              );
            }}
            onKeyDown={(event) => event.stopPropagation()}
          >
            <span>RH Correction</span>
            <span className="switch switch-sm" aria-hidden="true" />
          </button>
        )}
        {detailed && (
          <time dateTime={reading.updatedAt}>
            {new Date(reading.updatedAt).toLocaleTimeString("en-GB", {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            })}
          </time>
        )}
      </div>
      {detailed && (
        <div className="sensor-availability">
          <span className={`status-dot ${stale ? "offline" : ""}`} />
          {stale
            ? "Disconnected · last reading retained"
            : reading.calibrating
              ? "Cleaning & calibrating sensor"
              : reading.available
                ? reading.corrected
                  ? "RH-Corrected · Live sensor connected"
                  : live
                    ? "Live sensor connected"
                    : "Simulated sensor connected"
                : "Sensor not integrated"}
        </div>
      )}
    </article>
  );
}
