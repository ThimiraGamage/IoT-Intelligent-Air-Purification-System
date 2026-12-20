"""Build the slide figures and data/summary.json from data/history.csv."""
import csv
import json
import math
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
DATA = HERE / "data"
MAIN_DEVICE = "AERIS-C0B761A99B20"
LOCAL = timedelta(hours=5, minutes=30)

MAROON = "#660000"
MAROON_LIGHT = "#B35C5C"
GREY = "#595959"
GREY_LIGHT = "#D9D9D9"
TEAL = "#1F7A8C"
GREEN = "#2E7D32"
AMBER = "#E0A100"

plt.rcParams.update({
    "font.family": ["Open Sans", "Helvetica Neue", "Arial", "DejaVu Sans"],
    "font.size": 11,
    "axes.edgecolor": GREY,
    "axes.labelcolor": GREY,
    "xtick.color": GREY,
    "ytick.color": GREY,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.dpi": 220,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "savefig.facecolor": "white",
})


def num(v):
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def load():
    rows = list(csv.DictReader((DATA / "history.csv").open()))
    for r in rows:
        r["t"] = (datetime.strptime(r["updatedAt"], "%Y-%m-%dT%H:%M:%SZ") + LOCAL) if r["updatedAt"] else None
    return rows


def series(rows, field):
    pts = [(r["t"], num(r[field])) for r in rows if r["t"] and num(r[field]) is not None]
    return [p[0] for p in pts], [p[1] for p in pts]


def stats(vals):
    n = len(vals)
    mean = sum(vals) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / (n - 1)) if n > 1 else 0.0
    s = sorted(vals)
    return {"n": n, "mean": mean, "sd": sd, "min": s[0], "max": s[-1], "median": s[n // 2]}


def time_axis(ax):
    ax.xaxis.set_major_locator(mdates.HourLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))


def fig_pm25(rows):
    t, raw = series(rows, "pm25")
    _, cor = series(rows, "correctedPm25")
    th, rh = series(rows, "humidity")
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(t, raw, color=GREY, lw=1.1, label="PM2.5 raw (SPS30)")
    ax.plot(t, cor, color=MAROON, lw=1.4, label="PM2.5 RH-corrected")
    ax.axhline(15, color=GREEN, ls="--", lw=1, label="WHO 24-h guideline (15 µg/m³)")
    ax.set_ylabel("PM2.5 (µg/m³)")
    ax.set_xlabel("Local time, 18–19 Dec 2026")
    ax.set_ylim(0, 80)
    time_axis(ax)
    ax2 = ax.twinx()
    ax2.plot(th, rh, color=TEAL, lw=1, alpha=0.6, label="Relative humidity")
    ax2.set_ylabel("RH (%)", color=TEAL)
    ax2.tick_params(axis="y", colors=TEAL)
    ax2.set_ylim(50, 100)
    ax2.spines["right"].set_visible(True)
    ax2.spines["right"].set_color(TEAL)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=8.5, frameon=False, ncol=2)
    fig.savefig(FIG / "results_pm25.png")
    plt.close(fig)


STAGE_DUTIES = {25, 30, 50, 72, 88, 100}


def continuous_switch_time(auto):
    """First AUTO sample whose duty is not a v1 stage value: the continuous-AUTO firmware is running."""
    for r in auto:
        d = num(r["fanDutyPct"])
        if d is not None and int(d) not in STAGE_DUTIES:
            return r["t"]
    return None


def fig_auto(rows, switch_t=None):
    auto = [r for r in rows if r["mode"] == "auto" and r["t"]]
    t = [r["t"] for r in auto]
    pm = [num(r["correctedPm25"]) for r in auto]
    duty = [num(r["fanDutyPct"]) for r in auto]
    rpm = [num(r["fanRpm"]) for r in auto]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.step(t, duty, where="post", color=MAROON, lw=1.4, label="Fan PWM duty (%)")
    ax.set_ylabel("Fan duty (%)")
    ax.set_ylim(0, 110)
    ax.set_xlabel("Local time, 18–19 Dec 2026")
    time_axis(ax)
    ax2 = ax.twinx()
    ax2.plot(t, pm, color=GREY, lw=1, alpha=0.8, label="PM2.5 RH-corrected (µg/m³)")
    for y in (9, 25, 50):
        ax2.axhline(y, color=AMBER, ls=":", lw=1)
    ax2.plot([], [], color=AMBER, ls=":", lw=1, label="AUTO thresholds: 9 / 25 / 50 µg/m³")
    ax2.set_ylabel("PM2.5 (µg/m³)")
    ax2.set_ylim(0, 80)
    ax2.spines["right"].set_visible(True)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=8.5, frameon=False, ncol=2)
    if switch_t:
        ax.axvline(switch_t, color=TEAL, ls="--", lw=1)
        ax.text(switch_t, 104, " continuous AUTO firmware →", color=TEAL, fontsize=8, ha="right", va="center")
    ax.set_title("AUTO mode: staged firmware, then continuous firmware", fontsize=10, color=GREY, loc="left",
                 pad=30)
    fig.savefig(FIG / "results_auto_fan.png")
    plt.close(fig)
    return auto, rpm


def fig_growth(rows):
    rh = [num(r["humidity"]) for r in rows if num(r["humidity"]) is not None and num(r["growthFactor"]) is not None]
    gf = [num(r["growthFactor"]) for r in rows if num(r["humidity"]) is not None and num(r["growthFactor"]) is not None]
    xs = [x / 10 for x in range(300, 981)]
    ys = [1 + 0.15 * (x / 100) / (1 - x / 100) for x in xs]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(xs, ys, color=MAROON, lw=1.6, label="Model GF = 1 + 0.15·aw/(1−aw)")
    on = [(x, y) for x, y in zip(rh, gf) if y > 1.01]
    off = [(x, y) for x, y in zip(rh, gf) if y <= 1.01]
    ax.scatter([p[0] for p in on], [p[1] for p in on], s=6, color=TEAL, alpha=0.5,
               label="Logged on ESP32 (n = %d)" % len(on))
    ax.scatter([p[0] for p in off], [p[1] for p in off], s=10, color=AMBER, marker="x",
               label="Correction inactive, GF = 1 (n = %d)" % len(off))
    ax.set_xlabel("Relative humidity (%)")
    ax.set_ylabel("Hygroscopic growth factor GF (–)")
    ax.set_xlim(30, 100)
    ax.set_ylim(0.9, 3)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_title("κ-Köhler humidity correction (κ = 0.15)", fontsize=10, color=GREY, loc="left")
    fig.savefig(FIG / "backup_growth_factor.png")
    plt.close(fig)


def fig_env(rows):
    t, temp = series(rows, "temperature")
    tv, tvoc = series(rows, "tvocUgM3")
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(tv, tvoc, color=MAROON, lw=1.1, label="TVOC (µg/m³, WELL conversion)")
    ax.set_ylabel("TVOC (µg/m³)")
    ax.set_xlabel("Local time, 18–19 Dec 2026")
    time_axis(ax)
    ax2 = ax.twinx()
    ax2.plot(t, temp, color=TEAL, lw=1.1, label="Temperature (°C)")
    ax2.set_ylabel("Temperature (°C)", color=TEAL)
    ax2.tick_params(axis="y", colors=TEAL)
    ax2.set_ylim(20, 35)
    ax2.spines["right"].set_visible(True)
    ax2.spines["right"].set_color(TEAL)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper right", fontsize=8, frameon=False)
    ax.set_title("SGP41 TVOC and SHT41 temperature", fontsize=10, color=GREY, loc="left")
    fig.savefig(FIG / "backup_tvoc_temp.png")
    plt.close(fig)


def fig_outliers(all_rows):
    rows = [r for r in all_rows if r["deviceId"] == "AERIS-840511E9BFB4" and r["t"]]
    t, pm = series(rows, "pm25")
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.semilogy(t, pm, ls="none", marker=".", ms=2.5, color=GREY, label="PM2.5 raw, unit AERIS-8405 (n = %d)" % len(pm))
    ax.axhline(1000, color=MAROON, ls="--", lw=1, label="SPS30 rated range limit (1000 µg/m³)")
    ax.set_ylabel("PM2.5 raw (µg/m³, log)")
    ax.set_xlabel("Local date (2026)")
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.legend(frameon=False, fontsize=9)
    ax.set_title("Early bench unit: out-of-range spikes, so outlier filtering is needed", fontsize=10, color=GREY, loc="left")
    fig.savefig(FIG / "backup_outliers.png")
    plt.close(fig)


def block(ax, x, y, w, h, title, lines, fc, tc="white"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec="none"))
    ax.text(x + w / 2, y + h - 0.22, title, ha="center", va="top", color=tc, fontsize=11, weight="bold")
    ax.text(x + w / 2, y + h - 0.55, "\n".join(lines), ha="center", va="top", color=tc, fontsize=8.6,
            linespacing=1.35)


def arrow(ax, x1, y1, x2, y2, label=None, color=GREY, dashed=False, lx=0, ly=0.12):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14,
                                 color=color, lw=1.6, ls="--" if dashed else "-"))
    if label:
        ax.text((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, ha="center", va="bottom", fontsize=8,
                color=color)


def fig_block_diagram():
    fig, ax = plt.subplots(figsize=(11, 4.3))
    ax.set_xlim(0, 11)
    ax.set_ylim(0.45, 4.7)
    ax.axis("off")
    block(ax, 0.05, 1.05, 2.3, 2.6, "Sensing (I²C 0x44/69/59)", ["SHT41  T / RH", "SPS30  PM1/2.5/4/10 + TPS",
                                                               "SGP41  VOC / NOx index", "",
                                                               "[Sem 2] reference meter", "co-location"], GREY)
    block(ax, 3.0, 0.75, 2.6, 3.2, "ESP32 (240 MHz)", ["κ-Köhler RH correction", "US EPA 2024 AQI",
                                                       "WELL TVOC conversion", "Continuous AUTO + soft ramp",
                                                       "BLE + SoftAP Wi-Fi setup", "microSD CSV log (VSPI)",
                                                       "[Sem 2] predictive control"], MAROON)
    block(ax, 6.25, 2.5, 2.1, 1.45, "Actuation", ["Dual 12 V 4-wire fans", "25 kHz PWM: GPIO 25/26",
                                                 "[Sem 2] UV-C + interlock"], MAROON_LIGHT)
    block(ax, 6.25, 0.55, 2.1, 1.6, "Local UI (HSPI)", ["2.8\" ILI9341 TFT", "AQI gauge + 9 tiles",
                                                        "zero-flicker redraw"], MAROON_LIGHT)
    block(ax, 9.0, 2.5, 1.95, 1.45, "Firebase", ["/live 5 s · /history 60 s", "/control 1.5 s", "Auth + Hosting"], TEAL)
    block(ax, 9.0, 0.55, 1.95, 1.6, "OxyNest web app", ["React / TypeScript", "live charts, 0–100 %", "control, sharing"],
          TEAL)
    arrow(ax, 2.38, 2.35, 2.97, 2.35, "I²C")
    arrow(ax, 5.63, 3.25, 6.22, 3.25, "PWM")
    arrow(ax, 6.22, 2.85, 5.63, 2.85, "tach", lx=0, ly=-0.32)
    arrow(ax, 5.63, 1.35, 6.22, 1.35, "SPI")
    ax.plot([4.3, 4.3, 9.97], [3.98, 4.35, 4.35], color=TEAL, lw=1.6, solid_capstyle="butt")
    arrow(ax, 9.97, 4.35, 9.97, 3.98, color=TEAL)
    ax.text(7.1, 4.4, "Wi-Fi · persistent TLS HTTPS: telemetry up, commands down", ha="center", va="bottom",
            fontsize=8.5, color=TEAL)
    arrow(ax, 9.97, 2.47, 9.97, 2.18, color=TEAL)
    arrow(ax, 9.2, 2.18, 9.2, 2.47, color=TEAL)
    ax.text(9.25, 2.27, "control", fontsize=7.5, color=TEAL, ha="left")
    fig.savefig(FIG / "block_diagram.png")
    plt.close(fig)


def fig_gantt():
    tasks = [
        ("HEPA + carbon enclosure, airflow ducting", 0, 1.5, "Hardware"),
        ("UV-C interlock switch + MOSFET power stage", 0.5, 1.5, "Hardware"),
        ("Reference co-location: R², RMSE before/after κ", 0.5, 2, "Validation"),
        ("Data cleaning, Random Forest → LSTM forecast", 1, 2.5, "Model"),
        ("Chamber CADR/ACH, noise (dBA), power (W)", 2, 2, "Validation"),
        ("Predictive fan + UV-C dose control vs AUTO", 2.5, 1.5, "Model"),
        ("Statistics, dissertation + viva", 3, 2, "Report"),
    ]
    colors = {"Hardware": GREY, "Model": TEAL, "Validation": MAROON, "Report": MAROON_LIGHT}
    milestones = [(1.5, "Enclosure built"), (2.5, "Calibrated dataset"), (4, "CADR + model results"),
                  (5, "Dissertation + viva")]
    fig, ax = plt.subplots(figsize=(4.6, 3.9))
    for i, (name, start, dur, grp) in enumerate(tasks):
        ax.barh(i, dur, left=start, height=0.6, color=colors[grp], edgecolor="white")
    ax.set_yticks(range(len(tasks)))
    ax.set_yticklabels([t[0] for t in tasks], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 5.2)
    ax.set_xticks([0.5, 1.5, 2.5, 3.5, 4.5])
    ax.set_xticklabels(["M1", "M2", "M3", "M4", "M5"])
    ax.xaxis.tick_top()
    ax.tick_params(axis="x", length=0)
    ax.spines["bottom"].set_visible(False)
    ax.spines["top"].set_visible(True)
    for x in range(1, 6):
        ax.axvline(x, color=GREY_LIGHT, lw=0.8, zorder=0)
    for i, (x, lab) in enumerate(milestones):
        ax.plot(x, len(tasks) - 0.2, marker="D", color=AMBER, ms=13, clip_on=False)
        ax.text(x, len(tasks) - 0.2, str(i + 1), ha="center", va="center", fontsize=8, color="white",
                weight="bold")
    key = "   ".join(f"◆{i + 1} {lab}" for i, (_, lab) in enumerate(milestones))
    ax.text(2.6, len(tasks) + 0.45, "Milestones:  " + key, ha="center", va="top", fontsize=8.5, color=GREY)
    ax.set_ylim(len(tasks) + 0.4, -0.6)
    fig.savefig(FIG / "gantt_sem2.png")
    plt.close(fig)


def main():
    FIG.mkdir(exist_ok=True)
    all_rows = load()
    rows = [r for r in all_rows if r["deviceId"] == MAIN_DEVICE]
    stamped = [r for r in rows if r["t"]]
    span_min = (stamped[-1]["t"] - stamped[0]["t"]).total_seconds() / 60

    fig_block_diagram()
    fig_gantt()
    fig_pm25(stamped)
    switch_t = continuous_switch_time([r for r in stamped if r["mode"] == "auto"])
    auto, _ = fig_auto(stamped, switch_t)
    fig_growth(stamped)
    fig_env(stamped)
    fig_outliers(all_rows)

    def expected_stage(pm, voc):
        if pm > 50 or voc > 250:
            return 100
        if pm > 25 or voc > 180:
            return 72
        if pm > 9 or voc > 130:
            return 50
        return 30

    def expected_continuous(pm, voc):
        d_pm = 25 if pm <= 5 else 25 + 75 * min(1, (pm - 5) / 50)
        d_voc = 25 if voc <= 100 else 25 + 75 * min(1, (voc - 100) / 180)
        return round(max(d_pm, d_voc))

    checked = agree = c_checked = c_agree = 0
    c_err = []
    for r in auto:
        pm, voc, duty = num(r["correctedPm25"]), num(r["vocIndex"]) or 0, num(r["fanDutyPct"])
        if pm is None or duty is None:
            continue
        if switch_t and r["t"] >= switch_t:
            c_checked += 1
            err = abs(expected_continuous(pm, voc) - duty)
            c_err.append(err)
            c_agree += int(err <= 2)
        else:
            checked += 1
            agree += int(expected_stage(pm, voc) == duty)

    pm_raw = [v for v in (num(r["pm25"]) for r in rows) if v is not None]
    pm_cor = [v for v in (num(r["correctedPm25"]) for r in rows) if v is not None]
    rh = [v for v in (num(r["humidity"]) for r in rows) if v is not None]
    gf = [v for v in (num(r["growthFactor"]) for r in rows) if v is not None]
    rpm_max = max(v for v in (num(r["fanRpm"]) for r in rows) if v is not None)
    summary = {
        "device": MAIN_DEVICE,
        "start": stamped[0]["t"].strftime("%Y-%m-%d %H:%M"),
        "end": stamped[-1]["t"].strftime("%Y-%m-%d %H:%M"),
        "span_h": span_min / 60,
        "records": len(rows),
        "timestamped": len(stamped),
        "completeness_pct": 100 * len(stamped) / (span_min + 1),
        "pm_availability_pct": 100 * len(pm_raw) / len(rows),
        "pm25_raw": stats(pm_raw),
        "pm25_corrected": stats(pm_cor),
        "rh": stats(rh),
        "gf": stats(gf),
        "pm25_reduction_pct": 100 * (1 - stats(pm_cor)["mean"] / stats(pm_raw)["mean"]),
        "auto_checked": checked,
        "auto_agree_pct": 100 * agree / checked if checked else None,
        "continuous_switch": switch_t.strftime("%Y-%m-%d %H:%M") if switch_t else None,
        "continuous_checked": c_checked,
        "continuous_agree_pct": 100 * c_agree / c_checked if c_checked else None,
        "continuous_mean_abs_err": sum(c_err) / len(c_err) if c_err else None,
        "fan_rpm_max": rpm_max,
        "modes": Counter(r["mode"] for r in rows),
        "all_devices_records": len(all_rows),
        "devices": sorted({r["deviceId"] for r in all_rows}),
    }
    (DATA / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
