"""Build the speaker-script Word document (one section per presenter).

Run from presentation/:  ../.venv-pres/bin/python speaker_script/build_speaker_script.py
Numbers come from data/summary.json so they stay consistent with the deck and report.
"""
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_BREAK, WD_COLOR_INDEX, WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "BECS_First_Progress_Speaker_Scripts.docx"
S = json.loads((ROOT / "data" / "summary.json").read_text())

MAROON = RGBColor(0x66, 0x00, 0x00)
GREY = RGBColor(0x59, 0x59, 0x59)
RED = RGBColor(0xC0, 0x00, 0x00)
WPM = 140  # comfortable speaking pace for a 6-minute talk

PROJECT = "Design and Development of an IoT-Based Intelligent Air Monitoring and Purification System"

PEOPLE = {
    "bandara": dict(name="K. G. H. D. Bandara", short="Bandara", sid="EC/2022/037",
                    role="System Integration and Evaluation Lead"),
    "nimsara": dict(name="H. G. T. Nimsara", short="Nimsara", sid="EC/2022/052",
                    role="Calibration and Machine-Learning Lead"),
    "weerasekara": dict(name="W. M. P. Weerasekara", short="Weerasekara", sid="EC/2022/021",
                        role="Hardware, Airflow and UV-C Lead"),
    "bopage": dict(name="T. B. Bopage", short="Bopage", sid="EC/2022/016",
                   role="IoT, Dashboard and Experimental Lead"),
}
ORDER = ["bandara", "nimsara", "weerasekara", "bopage"]

rh = round(S["rh"]["mean"])
gf_ratio = S["pm25_raw"]["mean"] / S["pm25_corrected"]["mean"]
raw_m, cor_m = S["pm25_raw"]["mean"], S["pm25_corrected"]["mean"]
cont_ok = round(S["continuous_agree_pct"] * S["continuous_checked"] / 100)

# (key, slide no., title, who, seconds, what is on screen, script paragraphs, hand-over)
SLIDES = [
    ("title", 1, "Title", "bandara", 20,
     "Title slide. Stand still, look at the panel, smile, then start.",
     [
         "Good morning. We are presenting the design and development of an **IoT-based intelligent air monitoring "
         "and purification system**. I am Bandara, with my teammates Nimsara, Weerasekara and Bopage, and our "
         "principal supervisor is Dr. Kumarage. I will start with the problem we are solving.",
     ],
     None),
    ("problem", 2, "Problem, gap and objectives", "bandara", 60,
     "Left: The Problem and Research Gap. Right: the specification table and the objectives line.",
     [
         "[point to The Problem]  Cheap air purifiers have four weaknesses. First, optical PM sensors over-read in "
         "humid air, because particles absorb water and swell. In our own overnight test at about "
         f"**{rh} percent humidity**, the raw PM2.5 was **{gf_ratio:.1f} times** the corrected value. Second, they "
         "ignore gases such as VOCs and NOx. Third, fixed three-speed fans jump between noisy and weak. Fourth, "
         "they are reactive and app-locked: iPhones block Web Bluetooth, and there is no offline log.",
         "[point to Research Gap]  Earlier work treats data-driven control, UV-C optimisation and humidity "
         "correction separately. Our gap is one low-cost platform that combines and tests them together.",
         "[point to the table]  These are our measurable specifications, and every Semester 1 target is met on the "
         "prototype electronics. Forecasting and UV-C dose control remain Semester 2 objectives.",
     ],
     "Weerasekara will now explain the system design."),
    ("design", 3, "System design", "weerasekara", 70,
     "Block diagram at the top and three design-choice cards underneath.",
     [
         "[trace the block diagram from left to right]  Three Sensirion sensors, for temperature and humidity, "
         "particles, and VOC and NOx, share one I2C bus to an ESP32. The ESP32 corrects the humidity bias, "
         "calculates the US EPA 2024 air quality index, and runs the fan control. It drives two four-wire fans at "
         "25 kilohertz, shows the data on a TFT, and logs to microSD. Every 5 seconds it sends data to Firebase, "
         "and our OxyNest web app sends commands back.",
         "[point to the three cards]  Three design choices. One: digital Sensirion sensors instead of PMS5003 or "
         "MQ-135, which drift and give no size information. Two: the kappa-Köhler humidity correction. At "
         "80 percent humidity the growth factor is **1.6**, so a raw **32** becomes **20** micrograms per cubic "
         "metre, which is AQI 71. Three: continuous fan control, using the worse of the PM and VOC curves, from "
         "25 to 100 percent with a smooth ramp.",
     ],
     "Nimsara will now show what is built."),
    ("implementation", 4, "Implementation progress", "nimsara", 50,
     "Status table (Done / In progress / Planned), three photo placeholders (sensor node, TFT, web app) and the main-board schematic on the right.",
     [
         "[point to the table]  Everything marked Done is working hardware and software, not simulation: the sensor "
         "node with the correction maths, the TFT display, two PWM fans with continuous control, offline microSD "
         "logging, and the OxyNest web app, where **58 of 58 tests pass**. Wi-Fi is set up by Bluetooth, or by an "
         "iPhone portal.",
         "[point to the schematic]  In progress is the main board, with a 15-volt input, battery backup and MOSFET "
         "drivers. PCB layout is next. Semester 2 brings the enclosure, the UV-C interlock and calibration.",
         "[optional, not on the slide, cut if short]  One problem we solved: uploads failed because Bluetooth and "
         "the TLS handshake did not both fit in the ESP32's memory, so Bluetooth and the setup portal now shut down "
         "once Wi-Fi connects.",
     ],
     "Let me show the prototype running."),
    ("video", 5, "Demo video", "nimsara", 30,
     "Full-screen video (Fan_Only.mp4). Press play as you start speaking. Trim it to about 30 s beforehand.",
     [
         "[press play]  This is the prototype from power-up. You can see the OxyNest start screen, the sensors "
         "cleaning and conditioning, and then live readings: AQI, temperature, humidity and particle sizes. The "
         "same data appears in the web app, and from there we can change the fan speed remotely.",
     ],
     "Bopage will now present the results."),
    ("results", 6, "Testing and results", "bopage", 55,
     "Left: PM2.5 raw versus corrected graph. Right: sub-system test table. Bottom: logged-data check table.",
     [
         "[point to the test plan]  We tested each sub-system on the bench, and ran one unit overnight for "
         f"**{S['span_h']:.1f} hours**, one sample a minute. Everything shown is measured. App commands reach the "
         "ESP32 in about **1.5 seconds**, and the web app passes 58 of 58 tests.",
         f"[point to the graph]  Humidity stayed near {rh} percent, so the correction lowered mean PM2.5 from "
         f"**{raw_m:.1f} to {cor_m:.1f}** micrograms per cubic metre, a **{S['pm25_reduction_pct']:.0f} percent** "
         "reduction. That is still above the WHO guideline of 15. The fan controller followed its rule on all "
         f"{S['auto_checked']} staged samples, and the new continuous law was within 2 percent on "
         f"{cont_ok} of {S['continuous_checked']}.",
         f"Data delivery was {S['completeness_pct']:.1f} percent because of Wi-Fi gaps, so we also log to microSD. "
         "Without a reference meter we cannot yet claim accuracy. That is our first Semester 2 test.",
     ],
     "Bandara will now present the plan for Semester 2."),
    ("plan", 7, "Plan for Semester 2", "bandara", 45,
     "Left: roadmap line and Gantt chart. Right: two top risks, then the ethics and safety line.",
     [
         "[point to the Gantt chart]  Semester 2 has four steps. First, the HEPA and carbon enclosure with a "
         "hardware-interlocked UV-C stage. Second, calibration against a reference meter. Third, chamber tests "
         "for clean-air delivery rate, while we train Random Forest and LSTM forecasts. Fourth, predictive fan and "
         "UV-C control compared with our AUTO baseline.",
         "[point to the top risks]  Two main risks. Too little clean data for the LSTM: we keep a microSD backup "
         "log and are already logging on three units. And UV-C or 12-volt faults: a reed-switch interlock cuts "
         "the UV-C, and a star ground isolates the fan current. The dashboard is a monitor, not a certified alarm.",
     ],
     "[Go straight on to the summary, slide 8.]"),
    ("summary", 8, "Summary and acknowledgement", "bandara", 30,
     "Three numbered take-home points, then the acknowledgement box.",
     [
         "To summarise. We **built** the complete OxyNest electronics and software. We **found** that humid air "
         "makes cheap PM sensors read almost twice too high, and that our correction and fan control behave as "
         "designed. **Next** are the physical purifier, calibration, CADR tests and predictive control.",
         "We thank Dr. Kumarage, Dr. Seneviratne, Dr. Piyumal and the department's technical staff. Thank you. "
         "We are happy to take questions.",
     ],
     "[Go to slide 9, the closing slide, and stop talking at 6:00. The viva starts straight away.]"),
]

# Viva preparation: (question, answer) per person. Answers follow the guide (section 8) and the report.
VIVA = {
    "bandara": [
        ("What is your research gap, and what is novel?",
         "Earlier work covers data-driven purifier control, UV-C optimisation and sensor humidity correction "
         "separately. We do not claim that IoT monitors or smart purifiers are new. The novelty is the experimental "
         "integration of humidity-corrected sensing, prediction, airflow-dependent UV-C dose control and energy "
         "evaluation in one low-cost platform."),
        ("How big is the humidity problem, and how do you know?",
         f"In our {S['span_h']:.1f}-hour overnight run at a mean RH of {S['rh']['mean']:.1f} %, mean raw PM2.5 was "
         f"{raw_m:.1f} µg/m³ against {cor_m:.1f} µg/m³ after correction, which is {gf_ratio:.1f} times higher. "
         "That is measured, but it checks the model, not the true concentration. A reference meter is the first "
         "Semester 2 test."),
        ("What changed since the proposal, and why?",
         "PMS7003 became the Sensirion SPS30 (four mass bins, self-cleaning). SCD41 and BME680/SGP30 became SHT41 "
         "and SGP41 on one I2C bus. CO2 is no longer measured, because it is an occupancy indicator, not something a "
         "recirculating purifier removes. One fan became two with continuous control. The objectives are unchanged."),
        ("Which objectives are achieved, and which are not?",
         "O1 (sensing node) is built but not yet calibrated. O4 (fan control) and O5 (dashboard) are done in part. "
         "O2 (forecasting), O3 (purifier with interlocked UV-C) and the UV-C dose and comparison parts are Semester 2."),
        ("What if you cannot get a reference PM meter?",
         "We would co-locate with a public reference station or borrow a department monitor, and report the "
         "uncertainty honestly. Without any reference we could verify the correction only against its model, not "
         "claim accuracy."),
        ("How will you measure CADR in Semester 2?",
         "Sealed-chamber aerosol decay tests with the purifier off, to get the natural decay k_nat, and on at several "
         "PWM levels, to get k_p. We fit ln(C/C0) = −kt and compute CADR = V (k_p − k_nat), then ACH = CADR/V. We "
         "benchmark against a reference PM meter at controlled humidity."),
        ("What are the top risks, and the safety measures?",
         "Risks: no reference meter, too little clean data for LSTM, and UV-C or 12 V faults. For safety, the UV-C "
         "stage is enclosed with a hardware reed or micro-switch interlock that cuts power when the housing opens, "
         "and software cannot override it. The 12 V supply is isolated from the ESP32 rails, and the dashboard is "
         "labelled as a monitor, not a certified alarm."),
        ("What is the budget, and how much is spent?",
         "The concept note budget is LKR 130,000 for Semester 1 and LKR 85,000 for Semester 2, LKR 215,000 in total. "
         "[TO ADD: spent so far and remaining, from the group's records.]"),
        ("What did you personally do?",
         "[TO ADD: your own contributions, for example firmware integration, analysing the overnight dataset, "
         "preparing the report and presentation. Be specific and name the evidence.]"),
    ],
    "nimsara": [
        ("Why 25 kHz PWM instead of the Arduino default?",
         "The default is about 1 kHz, which is in the most sensitive range of human hearing and causes motor whine. "
         "The Intel 4-wire fan specification calls for 25 kHz (21 to 28 kHz allowed), which is above hearing."),
        ("Why do you release the PWM pin (floating input) at 100 %?",
         "A 12 V PC fan pulls its PWM input up to 5 V internally. Driving a 3.3 V push-pull high from the ESP32 "
         "clamps the line at 3.3 V, which some fans read as less than full speed. Detaching the PWM and making the "
         "pin an input lets the fan's own pull-up reach true maximum RPM."),
        ("Will the 0.8 A fan current burn the ESP32 ground?",
         "No. We use a star ground at the 12 V supply's negative terminal, so the motor current returns directly to "
         "its source. The single wire to the ESP32 ground carries under 1 mA of PWM signal reference."),
        ("Why separate the TFT and the SD card onto HSPI and VSPI?",
         "Sharing one SPI bus between a fast ILI9341 display and an SD card can cause MISO tri-state contention and "
         "lock-ups during file writes. TFT on HSPI (GPIO 13, 14, 33) and SD on VSPI (5, 18, 19, 23) removes "
         "the interference."),
        ("How did you remove the TFT lag, and what happens offline?",
         "Instead of redrawing whole cards, the display code draws static shells once and updates only the changed "
         "regions, with dirty-checks per element, so each update takes a few milliseconds with no flicker. If Wi-Fi "
         "or Firebase drops, the purifier keeps working locally: it reads sensors, runs AUTO, updates the TFT, logs to "
         "the microSD card and retries Wi-Fi about every 20 s."),
        ("Why both Bluetooth and a Wi-Fi setup portal?",
         "Android and desktop Chrome or Edge support one-click Web Bluetooth set-up, but iOS blocks it. The SoftAP "
         "portal (OxyNest-Setup-XXXX) gives iPhone users zero-app set-up. Both shut down once Wi-Fi connects to free "
         "RAM for the TLS handshake."),
        ("Is the schematic finished? Any known problem?",
         "It is in progress and PCB layout is next. During review we found that the fan and UV-C gate drives use "
         "GPIO 19 and 13, which the firmware already uses for the microSD and TFT buses. We will remap one side "
         "before layout. [TO ADD: confirm which side you will change.]"),
        ("What did you personally do?",
         "[TO ADD: your own contributions, for example the correction and AQI maths, planning calibration and the "
         "Random Forest / LSTM pipeline. Name the evidence.]"),
    ],
    "weerasekara": [
        ("Why kappa = 0.15?",
         "Indoor and urban aerosol is a mixture of weakly hygroscopic organics (kappa about 0.05 to 0.1) and "
         "moderately hygroscopic salts (about 0.5 to 0.6). Petters and Kreidenweis (2007) give about 0.15 to 0.3 "
         "for mixed continental or urban aerosol. We chose the conservative lower end so we do not over-correct dry "
         "dust, and we will fit it against a reference meter in Semester 2."),
        ("Why do you clamp RH at 98 %?",
         "As RH approaches 100 %, a_w/(1 − a_w) goes to infinity. Clamping at 98 % prevents a divide-by-zero and is "
         "valid for non-condensing indoor air. If asked: at 90 % RH the growth factor is 2.35, and at 98 % it is "
         "8.35, so above about 90 % the correction is very sensitive and we treat those readings with caution."),
        ("Why Sensirion I2C sensors instead of analog ones like the MQ-135?",
         "All three share two pins (GPIO 21 and 22) at addresses 0x44, 0x69 and 0x59. Their data are "
         "factory-calibrated and CRC-8 protected, so ESP32 ADC non-linearity does not matter. They also accept "
         "commands such as SPS30 fan cleaning and live RH/T compensation for the SGP41."),
        ("Why is the fan duty the maximum of the PM and VOC curves?",
         "So the fans respond to whichever pollutant is worse. A cooking event with low PM but high VOC still "
         "ramps them. Duty runs 25 to 100 %: 25 % at PM2.5 ≤ 5 µg/m³ or VOC index ≤ 100, and 100 % at PM2.5 "
         "≥ 55 µg/m³ or VOC index ≥ 280. The ramp is 2 % every 40 ms."),
        ("Why the 2024 EPA AQI, and show the worked example.",
         "The 2024 revision lowered the PM2.5 'Good' breakpoint to 9.0 µg/m³, so our categories match current EPA "
         "guidance. Example: RH 80 % gives GF = 1 + 0.15 × 0.8/0.2 = 1.60. A raw 32.0 becomes 20.0 µg/m³. "
         "AQI = (100 − 51)/(35.4 − 9.1) × (20.0 − 9.1) + 51 ≈ 71, which is Moderate."),
        ("What did you personally do?",
         "[TO ADD: your own contributions, for example the main-board schematic, fan and tachometer wiring, and the "
         "enclosure and UV-C interlock plan. Name the evidence, such as Figure 3.2 and the PCB project.]"),
    ],
    "bopage": [
        ("Why is the corrected PM2.5 still above the WHO guideline?",
         f"The corrected mean was {cor_m:.1f} µg/m³ against the WHO 24-hour guideline of 15 µg/m³. It was a closed "
         "indoor room overnight, and the correction is checked only against its model, not against a reference. "
         "We do not claim that this is the true concentration."),
        ("Why was only 86.7 % of the data delivered?",
         f"{S['timestamped']} of about 682 expected samples arrived. The gaps were Wi-Fi drop-outs. That is why the "
         "microSD logs every reading locally, and why we plan more clean data collection on three units."),
        ("What exactly did you verify about the AUTO controller?",
         f"Under the staged firmware it matched its rule on all {S['auto_checked']} samples. The firmware was "
         f"upgraded to a continuous law at {S['continuous_switch'][11:]} on 19 Dec; after that, {cont_ok} of "
         f"{S['continuous_checked']} samples were within 2 %. The two misses are most likely samples logged while "
         "the duty was still ramping, and we need more continuous-mode data to confirm."),
        ("How do you stop AUTO and TURBO switching back and forth?",
         "In continuous AUTO the fan speed changes smoothly with a 2 % per 40 ms ramp. For rule-triggered Turbo boosts "
         "on the dashboard there is a hysteresis band: trigger when C > C_threshold, return to AUTO only when "
         "C ≤ 0.75 × C_threshold."),
        ("Your early data had impossible values. What did you do?",
         "An early bench unit (AERIS-8405) logged PM2.5 values above the SPS30's rated 1,000 µg/m³ range. "
         "So the dataset needs outlier filtering before any modelling. It is shown on backup slide 10."),
        ("What did you personally do?",
         "[TO ADD: your own contributions, for example the web app, Firebase set-up, tests, and Semester 2 "
         "experiment plan. Name the evidence.]"),
    ],
}

TEAM_QA = [
    ("Which objectives are achieved so far?",
     "The sensing node, display, dual-fan control, logging and web dashboard work as a proof of concept. "
     "Calibration, forecasting models, the purifier enclosure and UV-C control are Semester 2."),
    ("What is the single biggest risk?",
     "Not having a reference PM instrument, because the calibration and every accuracy claim depend on it. "
     "Mitigation: borrow a department monitor, or co-locate with a public reference station."),
    ("What is the next thing you will do?",
     "Get the reference meter and co-locate at low, medium and high humidity, then build the HEPA and carbon "
     "enclosure with its UV-C interlock."),
    ("If you do not know the answer?",
     "Say so, then explain how you would find out. Never guess a number. Point to a backup slide if it helps "
     "(type the slide number, then Enter)."),
]


def words(text):
    return len(re.findall(r"\S+", re.sub(r"\[[^\]]*\]", "", text)))


def mmss(sec):
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def set_font(run, size=None, bold=None, italic=None, color=None):
    run.font.name = "Calibri"
    run._r.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Calibri")
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_rich(p, text, size=13, base_color=None):
    """**bold** = key number; [..] = stage direction; [TO ADD..] = highlighted placeholder."""
    for part in re.split(r"(\*\*.+?\*\*|\[[^\]]*\])", text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); set_font(r, size, bold=True, color=MAROON)
        elif part.startswith("[TO ADD"):
            r = p.add_run(part); set_font(r, size, color=RED)
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        elif part.startswith("["):
            r = p.add_run(part); set_font(r, size - 2, italic=True, color=GREY)
        else:
            r = p.add_run(part); set_font(r, size, color=base_color)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def para(doc, text="", size=11, bold=False, italic=False, color=None, align=None, before=0, after=4, keep=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    if keep:
        p.paragraph_format.keep_with_next = True
    if align:
        p.alignment = align
    if text:
        r = p.add_run(text); set_font(r, size, bold=bold, italic=italic, color=color)
    return p


def heading(doc, text, level=1):
    sizes = {0: 26, 1: 20, 2: 14, 3: 12}
    p = para(doc, text, size=sizes[level], bold=True, color=MAROON, before=10 if level > 1 else 0,
             after=4, keep=True)
    if level <= 1:
        pPr = p._p.get_or_add_pPr()
        bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        for k, v in (("val", "single"), ("sz", "8"), ("space", "1"), ("color", "660000")):
            bottom.set(qn(f"w:{k}"), v)
        bdr.append(bottom); pPr.append(bdr)
    return p


def table(doc, header, rows, widths, size=10):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, h in zip(t.rows[0].cells, header):
        c.paragraphs[0].text = ""
        r = c.paragraphs[0].add_run(h); set_font(r, size, bold=True, color=RGBColor(255, 255, 255))
        c.paragraphs[0].paragraph_format.keep_with_next = True
        shade(c, "660000")
    for row in rows:
        cells = t.add_row().cells
        for c, v in zip(cells, row):
            c.paragraphs[0].text = ""
            add_rich(c.paragraphs[0], str(v), size=size)
            c.paragraphs[0].paragraph_format.space_after = Pt(1)
    for row in t.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for c, w in zip(row.cells, widths):
            c.width = Cm(w)
    hdr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); hdr.append(th)
    return t


def page_break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def footer(doc):
    sec = doc.sections[0]
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("BECS 43816 · First Progress Presentation · Speaker scripts · page ")
    set_font(r, 9, color=GREY)
    r2 = p.add_run()
    set_font(r2, 9, color=GREY)
    for kind, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = txt
        r2._r.append(el)


def slide_block(doc, no, title, secs, show, paras, handover, last_slide_of_person=False):
    wc = sum(words(p) for p in paras)
    est = wc / WPM * 60
    heading(doc, f"Slide {no} · {title}", 2)
    p = para(doc, after=3, keep=True)
    r = p.add_run(f"Time budget {mmss(secs)}   ·   about {wc} words ≈ {mmss(est)} at a calm pace"); set_font(r, 10, bold=True, color=GREY)
    p = para(doc, after=6, keep=True)
    r = p.add_run("On screen: "); set_font(r, 10.5, bold=True, color=GREY)
    r = p.add_run(show); set_font(r, 10.5, italic=True, color=GREY)
    for idx, t in enumerate(paras):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(7)
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.keep_together = True
        p.paragraph_format.keep_with_next = idx < len(paras) - 1 or bool(handover)
        add_rich(p, t, size=13)
    if handover:
        p = para(doc, after=6, before=2)
        r = p.add_run("Hand-over:  "); set_font(r, 11, bold=True, color=MAROON)
        add_rich(p, handover, size=12)
    return wc, est


def main():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin = Cm(2.0); sec.bottom_margin = Cm(2.0)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    footer(doc)

    # ---------------- Cover and run of show ----------------
    para(doc, "FIRST PROGRESS PRESENTATION", size=11, bold=True, color=GREY, after=0)
    heading(doc, "Speaker Scripts", 0)
    para(doc, PROJECT, size=13, italic=True, color=GREY, after=2)
    para(doc, "BECS 43816 · Department of Physics & Electronics, University of Kelaniya · 21 December 2026",
         size=10.5, color=GREY, after=10)

    heading(doc, "Run of show: 6 minutes, then a 6-minute viva", 2)
    rows, cum = [], 0
    for key, no, title, who, secs, *_ in SLIDES:
        cum += secs
        rows.append([str(no), title, PEOPLE[who]["short"], mmss(secs), mmss(cum)])
    rows.append(["9", "Closing slide (stays on screen for the viva)", "Everyone", "viva", ""])
    rows.append(["10, 11", "Hidden backups: 10 = results and data, 11 = design details", "On request", "viva", ""])
    table(doc, ["Slide", "Title", "Presenter", "Time", "Elapsed"], rows, [1.6, 8.0, 3.2, 1.8, 2.0])

    para(doc, "", after=4)
    heading(doc, "Who speaks when", 2)
    for k in ORDER:
        slides = [str(no) for _, no, _, who, *_ in SLIDES if who == k]
        total = sum(secs for _, _, _, who, secs, *_ in SLIDES if who == k)
        p = para(doc, after=2)
        r = p.add_run(f"{PEOPLE[k]['short']}"); set_font(r, 11, bold=True, color=MAROON)
        r = p.add_run(f"   slide{'s' if len(slides) > 1 else ''} {', '.join(slides)}   ·   {mmss(total)}   ·   "
                      f"{PEOPLE[k]['role']}"); set_font(r, 11)

    heading(doc, "Before you present", 2)
    for t in [
        "Rehearse together with a timer. Stop at 6:00, because the viva starts straight away. If you run long, "
        "use the short version for each slide (given in each section).",
        "Do not read the slide. Glance at it, point to the part you are explaining, and speak to the panel.",
        "Slide 5 is the video. It is about 49 seconds long, so trim it to about 30 seconds in PowerPoint "
        "(Video Format > Trim Video) and test that it plays, with sound if it has any, on the presentation computer.",
        "Fill every red [TO ADD] marker on the slides and in the scripts: photos, references, budget spent and "
        "remaining, and your own contributions. Do not say a number you have not checked.",
        "Backup slides are hidden. In slide show, type 10 then Enter for results and data, or 11 then Enter for "
        "design details. (The older speaker notes in the deck still say 9 and 10; the video slide moved them.)",
        "Slide order follows the name tags on the slides: slide 3 Weerasekara, slide 4 Nimsara, slide 7 Bandara. "
        "The speaker notes inside the deck still list the older order. Slide 3 still says \"backup slide 9\"; "
        "the results backup is now slide 10. Slide 4 has a [TO ADD] photo placeholder to fill.",
        "Everyone must be able to explain every slide. The viva questions are asked of each member, not only of the "
        "person who presented that slide.",
    ]:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        add_rich(p, t, size=11)

    cp = para(doc, before=6)
    add_rich(cp, "Conventions: **maroon bold** = key number to say clearly.  [grey italic] = stage direction, do "
             "not say it.  [TO ADD: highlighted] = fill in before presenting.", size=11, base_color=GREY)

    # ---------------- One section per member ----------------
    summary_rows = []
    for k in ORDER:
        page_break(doc)
        person = PEOPLE[k]
        mine = [s for s in SLIDES if s[3] == k]
        total = sum(s[4] for s in mine)
        heading(doc, person["name"], 1)
        p = para(doc, after=2)
        r = p.add_run(f"{person['sid']}   ·   {person['role']}"); set_font(r, 12, color=GREY)
        p = para(doc, after=8)
        r = p.add_run(f"Your slides: {', '.join(str(s[1]) for s in mine)}   ·   speaking time {mmss(total)}")
        set_font(r, 12, bold=True, color=MAROON)

        for i, (key, no, title, who, secs, show, paras, handover) in enumerate(mine):
            wc, est = slide_block(doc, no, title, secs, show, paras, handover)
            summary_rows.append((person["short"], no, secs, est, wc))

        heading(doc, "If you are running late: the short version", 2)
        shorts = {
            "title": "Slide 1: say who you are and the project title, then hand to the problem. 10 seconds.",
            "problem": "Slide 2: humid air makes PM sensors read about twice too high, other purifiers ignore gases "
                       "and use jumpy fans, our gap is combining everything in one low-cost platform.",
            "design": "Slide 3: sensors to ESP32 to fans, display and cloud; humidity correction (80 % RH gives "
                      "32 down to 20 µg/m³); continuous fan control.",
            "implementation": "Slide 4: Done means real hardware and software; main board is in progress; "
                              "enclosure, UV-C and calibration are Semester 2.",
            "video": "Slide 5: play the video and say one sentence about what it shows.",
            "results": "Slide 6: overnight run, 39.6 down to 20.9 µg/m³ (−47 %), controller follows its rule, "
                       "accuracy still needs a reference meter.",
            "plan": "Slide 7: enclosure and UV-C, calibration, chamber tests and models, then predictive control. "
                    "Risks: too little clean data, UV-C and 12 V safety.",
            "summary": "Slide 8: built, found, next; thank the supervisors; ask for questions.",
        }
        for s in mine:
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            add_rich(p, shorts[s[0]], size=11)

        heading(doc, f"Viva preparation: {person['short']}", 2)
        para(doc, "Likely questions on your part, with short model answers. Say them in your own words.",
             size=10.5, italic=True, color=GREY, after=4, keep=True)
        table(doc, ["Question", "Short answer"], [[q, a] for q, a in VIVA[k]], [5.0, 11.6], size=10)

    # ---------------- Shared page ----------------
    page_break(doc)
    heading(doc, "Everyone: whole-project questions", 1)
    para(doc, "Any member can be asked these, whoever presented the slide.", size=11, italic=True, color=GREY, after=6)
    table(doc, ["Question", "Short answer"], [[q, a] for q, a in TEAM_QA], [5.0, 11.6], size=10)

    heading(doc, "Key numbers to remember", 2)
    table(doc, ["Item", "Value"], [
        ["Overnight run", f"{S['span_h']:.1f} h, 18–19 Dec 2026, one sample per minute, unit {S['device']}"],
        ["Mean relative humidity", f"{S['rh']['mean']:.1f} %  (growth factor mean {S['gf']['mean']:.2f})"],
        ["PM2.5, raw → corrected", f"{raw_m:.1f} → {cor_m:.1f} µg/m³  (−{S['pm25_reduction_pct']:.0f} %); WHO 24-h guideline 15"],
        ["AUTO controller", f"staged firmware: {S['auto_agree_pct']:.0f} % of {S['auto_checked']} samples; continuous "
                            f"(from {S['continuous_switch'][11:]}): {cont_ok} of {S['continuous_checked']} within ±2 %"],
        ["Data delivery", f"{S['timestamped']} of about 682 samples ({S['completeness_pct']:.1f} %)"],
        ["Worked example", "80 % RH → GF 1.60; raw 32.0 → 20.0 µg/m³; AQI 71 (Moderate)"],
        ["Firmware / app", "62 % flash, 21 % RAM; 58 of 58 web tests; command latency about 1.5 s"],
        ["Fans", f"two 4-wire fans, 25 kHz PWM, 25–100 % AUTO, ramp 2 % per 40 ms; max {S['fan_rpm_max']:,.0f} rpm logged"],
        ["Budget (concept note)", "LKR 130,000 Semester 1; LKR 85,000 Semester 2 (total 215,000)"],
    ], [5.0, 11.6], size=10)

    doc.save(str(OUTPUT))
    print("Saved", OUTPUT)
    print(f"{'who':12} {'slide':>5} {'budget':>7} {'est':>7} {'words':>6}")
    for who, no, secs, est, wc in summary_rows:
        flag = "  <-- over" if est > secs + 5 else ""
        print(f"{who:12} {no:>5} {mmss(secs):>7} {mmss(est):>7} {wc:>6}{flag}")
    print("total est", mmss(sum(r[3] for r in summary_rows)), "budget", mmss(sum(r[2] for r in summary_rows)))


if __name__ == "__main__":
    main()
