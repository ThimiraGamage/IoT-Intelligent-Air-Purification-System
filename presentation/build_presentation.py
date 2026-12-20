"""Fill the BECS First Progress template and write BECS_First_Progress_Presentation_Group.pptx.

Run make_figures.py first. Drop real photos/videos into assets/ (see ASSETS) and re-run to
replace the matching [TO ADD] placeholders.
"""
import copy
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template" / "BECS_First_Progress_Presentation_Template_6plus6.pptx"
OUTPUT = HERE / "BECS_First_Progress_Presentation_Group.pptx"
FIG = HERE / "figures"
ASSETS_DIR = HERE / "assets"
REPO = HERE.parent

S = json.loads((HERE / "data" / "summary.json").read_text())

MAROON = RGBColor(0x66, 0x00, 0x00)
GREY = RGBColor(0x59, 0x59, 0x59)
GREY_MID = RGBColor(0xA6, 0xA6, 0xA6)
GREY_LIGHT = RGBColor(0xF2, 0xF2, 0xF2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEAL = RGBColor(0x1F, 0x7A, 0x8C)
GREEN = RGBColor(0x2E, 0x7D, 0x32)
AMBER = RGBColor(0xB2, 0x6A, 0x00)
RED = RGBColor(0xB0, 0x00, 0x20)
FONT = "Open Sans"

MEMBERS = {
    "bandara": ("K G H D Bandara", "EC/2022/037"),
    "nimsara": ("H.G.T. Nimsara", "EC/2022/052"),
    "weerasekara": ("W M P Weerasekara", "EC/2022/021"),
    "bopage": ("T.B. Bopage", "EC/2022/016"),
}
SUPERVISOR = "Dr. W G C Kumarage"
CO_SUPERVISOR = "[TO ADD: Co-supervisor]"

ASSETS = {
    "hardware": "Photo of the assembled sensor node / purifier hardware",
    "tft": "Photo of the 2.8\" TFT display running",
    "pcb": "PCB layout or 3D render (EasyEDA PCB1)",
    "dashboard": "Screenshot of the OxyNest web dashboard (live data)",
}
IMAGE_EXT = (".png", ".jpg", ".jpeg")


def find_asset(name, exts=IMAGE_EXT):
    for ext in exts:
        p = ASSETS_DIR / f"{name}{ext}"
        if p.exists():
            return p
    return None


# ---------------------------------------------------------------- text helpers

def style_run(run, size=None, bold=None, color=None, italic=None, font=FONT):
    f = run.font
    if font:
        f.name = font
    if size:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    if color is not None:
        f.color.rgb = color


def set_runs(paragraph, text):
    """Replace a paragraph's text but keep the first run's formatting."""
    runs = paragraph.runs
    if not runs:
        paragraph.add_run().text = text
        return
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def add_text(slide, x, y, w, h, paragraphs, size=14, color=GREY, anchor=MSO_ANCHOR.TOP,
             align=PP_ALIGN.LEFT, margin=0.05):
    """paragraphs: list of str or list of (text, opts) segments; opts keys: bold, color, size, italic,
    bullet(bool), space_after, level."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    first = True
    for para in paragraphs:
        if isinstance(para, dict):
            segs, popts = para["segs"], para
        elif isinstance(para, str):
            segs, popts = [(para, {})], {}
        else:
            segs, popts = para, {}
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = popts.get("align", align)
        if popts.get("space_after") is not None:
            p.space_after = Pt(popts["space_after"])
        if popts.get("bullet"):
            set_bullet(p, popts.get("bullet_char", "•"), popts.get("level", 0))
        for text, opts in segs:
            r = p.add_run()
            r.text = text
            style_run(r, size=opts.get("size", popts.get("size", size)), bold=opts.get("bold", False),
                      color=opts.get("color", color), italic=opts.get("italic", False))
    return tb


def set_bullet(p, char="•", level=0):
    pPr = p._p.get_or_add_pPr()
    indent = 228600 + level * 228600
    pPr.set("marL", str(indent))
    pPr.set("indent", str(-228600))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    bu = pPr.makeelement(qn("a:buChar"), {"char": char})
    pPr.append(bu)


def B(text, **kw):
    return (text, dict(bold=True, **kw))


def T(text, **kw):
    return (text, kw)


def box(slide, x, y, w, h, fill=GREY_LIGHT, line=None, dashed=False, radius=True):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        shp.adjustments[0] = 0.06
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1.25)
        if dashed:
            ln = shp.line._get_or_add_ln()
            ln.append(ln.makeelement(qn("a:prstDash"), {"val": "dash"}))
    shp.shadow.inherit = False
    shp.text_frame.text = ""
    return shp


def header_bar(slide, x, y, w, text, color=MAROON, size=13):
    shp = box(slide, x, y, w, 0.34, fill=color, radius=False)
    tf = shp.text_frame
    tf.margin_left = Inches(0.1)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = text
    style_run(r, size=size, bold=True, color=WHITE)
    return shp


def placeholder(slide, x, y, w, h, label, size=11):
    shp = box(slide, x, y, w, h, fill=WHITE, line=GREY_MID, dashed=True)
    tf = shp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = f"[TO ADD: {label}]"
    style_run(r, size=size, color=RED, italic=True)
    return shp


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def picture_fit(slide, path, x, y, w, h):
    """Place an image centred inside the (x, y, w, h) box, keeping its aspect ratio."""
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y))
    ar = pic.width / pic.height
    bw, bh = Inches(w), Inches(h)
    if bw / bh > ar:
        pic.height = bh
        pic.width = int(bh * ar)
    else:
        pic.width = bw
        pic.height = int(bw / ar)
    pic.left = int(Inches(x) + (bw - pic.width) / 2)
    pic.top = int(Inches(y) + (bh - pic.height) / 2)
    return pic


def asset_or_placeholder(slide, name, x, y, w, h, caption=None):
    path = find_asset(name)
    if path:
        picture_fit(slide, path, x, y, w, h - (0.25 if caption else 0))
    else:
        placeholder(slide, x, y, w, h - (0.25 if caption else 0), ASSETS[name], size=10)
    if caption:
        add_text(slide, x, y + h - 0.27, w, 0.27, [caption], size=9, color=GREY, align=PP_ALIGN.CENTER)


def table(slide, x, y, w, rows, col_w, size=10.5, header_fill=MAROON, row_h=0.28, fills=None):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w),
                                   Inches(row_h * len(rows)))
    tbl = shape.table
    tblPr = tbl._tbl.tblPr
    style = tblPr.find(qn("a:tableStyleId"))
    if style is None:
        style = tblPr.makeelement(qn("a:tableStyleId"), {})
        tblPr.append(style)
    style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # "No Style, Table Grid"
    for i, cw in enumerate(col_w):
        tbl.columns[i].width = Inches(cw)
    for ri, row in enumerate(rows):
        tbl.rows[ri].height = Inches(row_h)
        for ci, val in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.025)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            segs = val if isinstance(val, list) else [(val, {})]
            p = tf.paragraphs[0]
            for text, opts in segs:
                r = p.add_run()
                r.text = text
                if ri == 0:
                    style_run(r, size=size, bold=True, color=WHITE)
                else:
                    style_run(r, size=opts.get("size", size), bold=opts.get("bold", False),
                              color=opts.get("color", GREY), italic=opts.get("italic", False))
            cell.fill.solid()
            if ri == 0:
                cell.fill.fore_color.rgb = header_fill
            elif fills and fills.get((ri, ci)):
                cell.fill.fore_color.rgb = fills[(ri, ci)]
            else:
                cell.fill.fore_color.rgb = WHITE if ri % 2 else GREY_LIGHT
    return shape


def status(text):
    color = {"Done": GREEN, "In progress": AMBER, "Not started": RED}[text]
    return [(text, {"bold": True, "color": color})]


# ------------------------------------------------------------- slide helpers

def set_presenter(slide, key):
    name, number = MEMBERS[key]
    for shp in slide.shapes:
        targets = shp.shapes if shp.shape_type == 6 else [shp]
        for t in targets:
            if t.has_text_frame and "EC/20xx" in t.text_frame.text:
                t.text_frame.word_wrap = False
                paras = t.text_frame.paragraphs
                set_runs(paras[0], name)
                set_runs(paras[1], number)


def remove_hints(slide):
    for shp in list(slide.shapes):
        if shp.name == "Template hint":
            shp._element.getparent().remove(shp._element)


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def delete_slide(prs, index):
    sldIdLst = prs.slides._sldIdLst
    sldId = sldIdLst[index]
    prs.part.drop_rel(sldId.rId)
    sldIdLst.remove(sldId)


def fmt(v, d=1):
    return f"{v:,.{d}f}"


# ------------------------------------------------------------------- slides

def slide_title(prs):
    s = prs.slides[0]
    for shp in s.shapes:
        if shp.has_text_frame and "Principal Supervisor" in shp.text_frame.text:
            paras = shp.text_frame.paragraphs
            runs = paras[1].runs
            runs[0].text = SUPERVISOR
            runs[1].text = "\t\t\t\t\t"
            runs[2].text = CO_SUPERVISOR
            set_runs(paras[2], "")
            for r in runs[2:3]:
                r.font.color.rgb = RED
                r.font.italic = True
    set_notes(s, """RUN SHEET: 6-minute presentation + 6-minute viva
Slide 1  Title  0:20  K G H D Bandara
Slide 2  Problem, gap and objectives  1:00  K G H D Bandara  (ILO 1-2)
Slide 3  System design  1:10  H.G.T. Nimsara  (ILO 3)
Slide 4  Implementation progress  1:20  W M P Weerasekara  (ILO 3)
Slide 5  Testing and results  0:55  T.B. Bopage  (ILO 4)
Slide 6  Plan for Semester 2  0:45  T.B. Bopage  (ILO 5)
Slide 7  Summary and acknowledgement  0:30  K G H D Bandara  (ILO 6)
Slide 8  Closing slide: stays on screen for the viva
Total 6:00, then a 6-minute viva.

SCRIPT (Bandara, 0:20)
Good morning. We are presenting "Design and Development of an IoT-Based Intelligent Air Monitoring and Purification System". Our team is Bandara, Nimsara, Weerasekara and Bopage, supervised by Dr. W G C Kumarage. I will start with the problem and our objectives.

BEFORE YOU PRESENT
- Fill every red [TO ADD: ...] marker (co-supervisors, photos, video, budget, references).
- Rehearse with a timer. Stop at 6:00, because the viva starts straight away.""")


def slide_problem(prs):
    s = prs.slides[1]
    set_presenter(s, "bandara")
    remove_hints(s)
    raw, cor = S["pm25_raw"]["mean"], S["pm25_corrected"]["mean"]
    gf = raw / cor

    header_bar(s, 2.05, 1.2, 5.0, "THE PROBLEM")
    add_text(s, 2.05, 1.58, 5.0, 1.75, [
        {"segs": [T("Low-cost IoT purifiers are "), B("reactive", color=MAROON),
                  T(": the fan reacts only after a fixed threshold is crossed.")], "bullet": True, "space_after": 4},
        {"segs": [T("Optical PM sensors "), B("over-read in humid air", color=MAROON),
                  T(" (hygroscopic particle growth).")], "bullet": True, "space_after": 4},
        {"segs": [T("Our own indoor run at "), B(f"{S['rh']['mean']:.0f} % RH", color=MAROON),
                  T(": raw PM2.5 read "), B(f"{gf:.1f}×", color=MAROON),
                  T(f" the corrected value ({raw:.1f} vs {cor:.1f} µg/m³; WHO 24-h guideline 15 µg/m³).")],
         "bullet": True},
    ], size=12.5)

    header_bar(s, 0.5, 3.45, 6.55, "RESEARCH GAP")
    add_text(s, 0.5, 3.83, 6.55, 1.95, [
        {"segs": [T("Data-driven purifier control saves energy while holding PM2.5 "), T("[1]", color=MAROON)],
         "bullet": True, "space_after": 3},
        {"segs": [T("UVGI output has been optimised under changing operating conditions "), T("[2]", color=MAROON)],
         "bullet": True, "space_after": 3},
        {"segs": [T("Low-cost PM sensors need RH correction and reference co-location "), T("[3]", color=MAROON)],
         "bullet": True, "space_after": 6},
        {"segs": [B("Gap: ", color=MAROON),
                  T("no low-cost platform combines short-term prediction, airflow-aware UV-C dose control "
                    "and energy evaluation in one experimentally tested system.")]},
    ], size=12)
    add_text(s, 0.5, 5.4, 6.55, 0.8, [
        {"segs": [B("Changed since proposal: ", color=MAROON),
                  T("PMS7003 → Sensirion SPS30; SCD41 + BME680/SGP30 → SHT41 + SGP41 on one I2C bus "
                    "(SHT41 compensates SGP41). CO₂ sensor not fitted yet.")]},
        {"segs": [T("[1]–[3]: [TO ADD: full IEEE references]", color=RED, italic=True, size=9)]},
    ], size=10.5)

    header_bar(s, 7.3, 1.2, 5.55, "OBJECTIVES (CONCEPT NOTE)")
    rows = [
        ["#", "Objective", "Measured by"],
        ["O1", "Calibrated ESP32 node: PM, T/RH, VOC/NOx", "PM2.5 error vs reference (MAE, R²)"],
        ["O2", "Random Forest vs LSTM short-term forecast", "RMSE / MAE, chronological test set"],
        ["O3", "Purifier: filter + adsorption + interlocked UV-C", "PM / TVOC decay rate"],
        ["O4", "Fan PWM + UV-C controller at target dose", "UV-dose tracking error, energy (Wh)"],
        ["O5", "Compare with threshold control; web/mobile view", "Decay, energy, stability vs baseline"],
    ]
    table(s, 7.3, 1.6, 5.55, rows, [0.45, 2.75, 2.35], size=10, row_h=0.62)
    add_text(s, 7.3, 5.45, 5.55, 0.5, [
        {"segs": [T("Numeric targets per objective: [TO ADD: agree with supervisor]", color=RED, italic=True)]},
    ], size=10)

    set_notes(s, f"""Time 1:00  |  Presenter: K G H D Bandara  |  ILO 1-2

SCRIPT
- Problem: most low-cost air purifiers are reactive. They switch the fan only after a fixed threshold is crossed, and their cheap optical particle sensors over-read when the air is humid, because particles absorb water and grow.
- Our own data shows this: during an overnight run at about {S['rh']['mean']:.0f} percent humidity, the raw PM2.5 reading was {gf:.1f} times the humidity-corrected value ({raw:.1f} versus {cor:.1f} micrograms per cubic metre). Even corrected, it is above the WHO 24-hour guideline of 15.
- Gap: earlier work has looked at data-driven purifier control, UV-C output optimisation and sensor humidity correction separately. No low-cost platform combines prediction, airflow-aware UV-C dose control and energy evaluation, and tests them together.
- Our five objectives come from the concept note: a calibrated sensing node, Random Forest versus LSTM forecasting, a purifier with filter, adsorption and an interlocked UV-C stage, a coupled fan and UV-C controller, and a comparison against threshold control with a web dashboard.
- Change since the proposal: we moved to Sensirion SPS30, SHT41 and SGP41 sensors on one I2C bus. The SHT41 supplies humidity and temperature compensation to the SGP41. The CO2 sensor is not fitted yet.

VIVA PREP: why CO2 is a ventilation indicator and not a removal target; why UV-C is supplemental to filtration; what kappa-Koehler growth means.""")


def slide_design(prs):
    s = prs.slides[2]
    set_presenter(s, "nimsara")
    remove_hints(s)
    picture(s, FIG / "block_diagram.png", 2.05, 1.12, w=10.8)
    cards = [
        ("Sensirion I2C sensor set",
         "SPS30 (PM1–PM10), SHT41 (T/RH), SGP41 (VOC/NOx) share one 100 kHz bus. SHT41 RH/T is fed to the "
         "SGP41 for compensation; the SPS30 runs a 10 s fan clean at boot."),
        ("κ-Köhler RH correction",
         f"GF = 1 + 0.15·aw/(1−aw), PM_corr = PM_raw / GF. At 86 % RH, GF ≈ 1.9. Logged GF matched the model on "
         f"all active samples (backup slide 9)."),
        ("4-wire PWM fan, 25 kHz + tacho",
         f"Inaudible PWM with RPM feedback; 5 stages at 30/50/72/88/100 % duty. Peak measured speed "
         f"{S['fan_rpm_max']:,.0f} rpm. AUTO thresholds: PM2.5 9/25/50 µg/m³, VOC index 130/180/250."),
    ]
    w, gap, y = 3.52, 0.12, 5.27
    for i, (title, body) in enumerate(cards):
        x = 1.95 + i * (w + gap)
        box(s, x, y, w, 1.38, fill=GREY_LIGHT)
        add_text(s, x + 0.08, y + 0.04, w - 0.16, 1.32, [
            {"segs": [B(title, color=MAROON, size=12)], "space_after": 2},
            {"segs": [T(body)]},
        ], size=9.5)
    set_notes(s, f"""Time 1:10  |  Presenter: H.G.T. Nimsara  |  ILO 3

SCRIPT
- Block diagram: three Sensirion sensors feed the ESP32 over I2C. The ESP32 corrects the readings, computes AQI and TVOC, runs the control logic, drives the fan with PWM and reads back its RPM, and draws the local display over SPI. Over Wi-Fi it streams live data every 5 seconds and history every 60 seconds to Firebase. The web dashboard reads that data and can send control commands back.
- Design choice 1: Sensirion I2C sensors. All three share one bus, the SHT41 gives the SGP41 its humidity and temperature compensation, and the SPS30 can clean its own fan.
- Design choice 2: humidity correction. We use the kappa-Koehler growth factor with kappa = 0.15. At 86 percent humidity the factor is about 1.9, so the raw reading is roughly halved. This calculation is our check against the specification, and the logged growth factor follows the model (backup slide 9).
- Design choice 3: a 25 kHz four-wire PWM fan with tachometer feedback, giving five quiet speed stages. AUTO mode is the threshold controller that we will use as our baseline.
- Planned in Semester 2: the predictive controller and the reference co-location.

VIVA PREP: why 25 kHz (above hearing range, the Intel 4-wire fan spec); why Stage 5 releases the pin; the TVOC conversion (ln(501 - VOC index) - 6.24) x -996.94; the pin map is on backup slide 9.""")


def slide_implementation(prs):
    s = prs.slides[3]
    set_presenter(s, "weerasekara")
    remove_hints(s)
    rows = [
        ["Semester 1 work package", "Status", "Evidence"],
        ["ESP32 + SPS30 / SHT41 / SGP41 sensing", status("Done"), "main_code.ino"],
        ["Firebase RTDB + OxyNest web dashboard", status("Done"), f"{S['all_devices_records']:,} records, 3 units"],
        ["2.8\" TFT UI, PWM fan + RPM, BLE setup", status("Done"), "display_ui.h"],
        ["AUTO threshold controller (baseline)", status("Done"), "Slide 5"],
        ["PCB design (EasyEDA)", status("In progress"), "PCB/Air_Purifier"],
        ["Purifier build: filter, carbon, UV-C", status("In progress"), "[TO ADD]"],
        ["Reference co-location + calibration", status("Not started"), "Semester 2"],
        ["Data cleaning + Random Forest", status("Not started"), "Semester 2"],
        ["Fan airflow + UV-C characterisation", status("Not started"), "Semester 2"],
    ]
    table(s, 2.25, 1.2, 6.0, rows, [3.4, 1.1, 1.5], size=10, row_h=0.34)

    add_text(s, 0.5, 4.75, 7.7, 1.9, [
        {"segs": [B("Problem solved: ", color=MAROON),
                  T("Firebase HTTPS uploads failed (\"connection refused\") because the BLE stack and the TLS "
                    "handshake did not both fit in ESP32 heap. Fix: shut down Bluedroid once Wi-Fi connects; "
                    "hold BOOT for 3 s to re-enter BLE setup. Uploads have been stable since.")],
         "space_after": 6},
        {"segs": [B("Demo (30 s): ", color=MAROON),
                  T("live readings on TFT + dashboard, then a remote mode change.  "),
                  T("[TO ADD: assets/demo.mp4 as the backup video]", color=RED, italic=True)]},
    ], size=11)

    x0, y0, cw, ch = 8.45, 1.2, 2.2, 1.75
    asset_or_placeholder(s, "hardware", x0, y0, cw, ch, "Sensor node (real)")
    asset_or_placeholder(s, "tft", x0 + cw + 0.1, y0, cw, ch, "TFT display (real)")
    asset_or_placeholder(s, "pcb", x0, y0 + ch + 0.08, cw, ch, "PCB design")
    asset_or_placeholder(s, "dashboard", x0 + cw + 0.1, y0 + ch + 0.08, cw, ch, "Web dashboard")
    render = REPO / "web-dashboard" / "public" / "purifier-prototype.jpeg"
    if render.exists():
        picture_fit(s, render, x0, y0 + 2 * ch + 0.16, 2 * cw + 0.1, 1.2)
        add_text(s, x0, y0 + 2 * ch + 1.36, 2 * cw + 0.1, 0.25,
                 ["Enclosure concept render (not built yet)"], size=9, align=PP_ALIGN.CENTER)
    demo = find_asset("demo", (".mp4", ".mov"))
    if demo:
        poster = find_asset("hardware") or FIG / "block_diagram.png"
        s.shapes.add_movie(str(demo), Inches(x0), Inches(y0), Inches(2 * cw + 0.1), Inches(2 * ch),
                           poster_frame_image=str(poster), mime_type="video/mp4")
    set_notes(s, f"""Time 1:20  |  Presenter: W M P Weerasekara  |  ILO 3

SCRIPT
- What we have built (real hardware, not simulation): the ESP32 node with all three Sensirion sensors, the 2.8-inch TFT interface, the PWM fan with RPM sensing, Bluetooth Wi-Fi setup, SD-card logging, Firebase streaming and the OxyNest web dashboard with sign-in and device ownership. Three units have logged {S['all_devices_records']:,} history records.
- In progress: the PCB is designed in EasyEDA, and the purifier build with filter, carbon and UV-C stage is under way.
- Not started yet: reference co-location, the Random Forest baseline, and airflow and UV-C characterisation. These move to Semester 2.
- One problem we solved: Firebase uploads failed with "connection refused" because Bluetooth and the HTTPS (TLS) handshake did not both fit in ESP32 memory. We now shut down Bluetooth after Wi-Fi connects, and a 3-second BOOT press re-enters setup.
- Demo, 30 seconds: show the live TFT and dashboard, then change the mode remotely. Keep the recorded video ready in case the live demo fails.
- Note: the large picture is a concept render of the enclosure. It has not been built yet.""")


def slide_results(prs):
    s = prs.slides[4]
    set_presenter(s, "bopage")
    remove_hints(s)
    add_text(s, 2.05, 1.12, 10.8, 0.62, [
        {"segs": [B("Test plan: ", color=MAROON),
                  T(f"{S['span_h']:.1f}-hour overnight indoor run of one unit ({S['start'][8:10]}–{S['end'][8:10]} Dec), "
                    "1-min history logged to Firebase. Checks: data delivery, RH correction, AUTO control. "
                    "All results below are measured; no reference instrument yet.")]},
    ], size=11)
    picture_fit(s, FIG / "results_pm25.png", 0.45, 1.72, 6.15, 3.3)
    picture_fit(s, FIG / "results_auto_fan.png", 6.72, 1.72, 6.15, 3.3)
    rows = [
        ["Test", "Specification", "Measured result", "Verdict"],
        ["Data delivery (60 s history)", f"{int(S['span_h'] * 60) + 1} samples expected",
         f"{S['timestamped']} received ({S['completeness_pct']:.1f} %)",
         [("Partial: Wi-Fi gaps", {"bold": True, "color": AMBER})]],
        ["RH correction", "GF per κ = 0.15 model",
         f"Mean GF {S['gf']['mean']:.2f}: PM2.5 {S['pm25_raw']['mean']:.1f} → {S['pm25_corrected']['mean']:.1f} µg/m³ "
         f"(−{S['pm25_reduction_pct']:.0f} %)", [("Meets", {"bold": True, "color": GREEN})]],
        ["AUTO threshold control", "Stage follows 9/25/50 rule",
         f"{S['auto_agree_pct']:.1f} % of {S['auto_checked']} samples", [("Meets", {"bold": True, "color": GREEN})]],
        ["Accuracy vs reference", "[TO ADD: target]", "Not measured yet",
         [("Semester 2", {"bold": True, "color": RED})]],
    ]
    table(s, 0.5, 5.1, 12.35, rows, [2.6, 2.75, 4.95, 2.05], size=10, row_h=0.3)
    set_notes(s, f"""Time 0:55  |  Presenter: T.B. Bopage  |  ILO 4

SCRIPT
- Test plan: we ran one unit indoors overnight for {S['span_h']:.1f} hours, from {S['start']} to {S['end']} local time, logging one sample a minute to Firebase. Everything shown here is measured.
- Left graph: raw PM2.5 against humidity-corrected PM2.5, with relative humidity. Humidity stayed around {S['rh']['mean']:.0f} percent, so the correction lowered the mean from {S['pm25_raw']['mean']:.1f} to {S['pm25_corrected']['mean']:.1f} micrograms per cubic metre, a {S['pm25_reduction_pct']:.0f} percent reduction. That is still above the WHO 15 guideline. The morning spikes are real events in the room.
- Right graph: in AUTO mode the fan duty steps with the PM2.5 thresholds. The stage matched the threshold rule in {S['auto_agree_pct']:.1f} percent of {S['auto_checked']} samples.
- Data delivery: we received {S['timestamped']} of the expected samples ({S['completeness_pct']:.1f} percent). The gaps come from Wi-Fi drops, which is why we also log to the SD card.
- What this means: the pipeline and baseline controller work. Without a reference instrument we cannot yet claim accuracy, so calibration is the first task in Semester 2.

Uncertainty: PM2.5 corrected = {S['pm25_corrected']['mean']:.1f} ± {S['pm25_corrected']['sd']:.1f} µg/m³ (mean ± SD, n = {S['pm25_corrected']['n']}). More graphs are on backup slide 10.""")


def slide_plan(prs):
    s = prs.slides[5]
    set_presenter(s, "bopage")
    remove_hints(s)
    picture_fit(s, FIG / "gantt_sem2.png", 0.4, 1.85, 7.65, 3.9)
    add_text(s, 0.45, 5.85, 7.5, 0.5, [
        {"segs": [T("M1–M5 = Semester 2 months [TO ADD: dates] · Task owners: [TO ADD]", color=RED, italic=True)]},
    ], size=10)
    add_text(s, 2.05, 1.15, 6.0, 0.5, [
        {"segs": [B("From the concept note: ", color=MAROON),
                  T("calibrate → model → integrate predictive control → evaluate vs threshold.")]},
    ], size=11)

    header_bar(s, 8.25, 1.2, 4.6, "TOP RISKS")
    rows = [
        ["Risk", "Mitigation"],
        ["No reference PM instrument", "[TO ADD: dept. / borrowed monitor]; else co-locate with a public station"],
        ["Too little clean data for LSTM", f"SD-card backup log, outlier filter, collect now on 3 units"],
        ["UV-C exposure hazard", "Sealed chamber + door interlock; report dose, not pathogen kill"],
    ]
    table(s, 8.25, 1.6, 4.6, rows, [1.65, 2.95], size=9.5, row_h=0.62)

    header_bar(s, 8.25, 4.25, 4.6, "BUDGET (LKR)")
    add_text(s, 8.25, 4.62, 4.6, 1.0, [
        {"segs": [T("Allocated: Sem 1 130,000 · Sem 2 85,000")], "space_after": 2},
        {"segs": [T("Spent: "), T("[TO ADD]", color=RED, italic=True), T("  ·  Remaining: "),
                  T("[TO ADD]", color=RED, italic=True)], "space_after": 2},
        {"segs": [T("Still to buy: "), T("[TO ADD]", color=RED, italic=True)]},
    ], size=10.5)
    add_text(s, 8.25, 5.7, 4.6, 0.9, [
        {"segs": [B("Ethics & safety: ", color=MAROON),
                  T("UV-C sealed and interlocked, mains isolated; Firebase sign-in with per-user device "
                    "ownership; no personal or health data collected.")]},
    ], size=10)
    set_notes(s, """Time 0:45  |  Presenter: T.B. Bopage  |  ILO 5

SCRIPT
- The Semester 2 plan follows the concept note. First, calibration against a reference and the UV-C interlock and airflow tests. Next, the Random Forest baseline and then LSTM training with chronological validation. Then the predictive fan and UV-C dose controller, and finally the comparison with our threshold baseline on PM and TVOC decay and energy. Writing runs in parallel from month 3.
- Milestones: calibrated dataset, model selected, evaluation complete, final submission.
- Top risks: no reference instrument, too little clean data for the LSTM, and UV-C exposure. Mitigations are on the slide.
- Budget: LKR 130,000 for Semester 1 and 85,000 for Semester 2, per the concept note. [TO ADD: spent and remaining.]
- Safety and ethics: the UV-C stage is sealed and interlocked, and mains wiring is isolated. The system uses Firebase sign-in with per-user device ownership and collects no personal data.""")


def slide_summary(prs):
    s = prs.slides[6]
    set_presenter(s, "bandara")
    remove_hints(s)
    points = [
        ("1", "Built",
         f"A working IoT sensing node: SPS30 + SHT41 + SGP41, TFT UI, 25 kHz PWM fan, BLE setup, Firebase and "
         f"web dashboard. Three units have logged {S['all_devices_records']:,} records."),
        ("2", "Found",
         f"Humid indoor air ({S['rh']['mean']:.0f} % RH) makes low-cost PM2.5 read about "
         f"{S['pm25_raw']['mean'] / S['pm25_corrected']['mean']:.1f}× too high. The RH correction and threshold control "
         f"work as designed ({S['auto_agree_pct']:.1f} % agreement)."),
        ("3", "Next",
         "Reference calibration, Random Forest / LSTM forecasting, then predictive fan + UV-C dose control "
         "tested against the threshold baseline."),
    ]
    y = 1.3
    for num, title, body in points:
        circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(2.15), Inches(y + 0.08), Inches(0.62), Inches(0.62))
        circ.fill.solid()
        circ.fill.fore_color.rgb = MAROON
        circ.line.fill.background()
        circ.shadow.inherit = False
        p = circ.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = num
        style_run(r, size=20, bold=True, color=WHITE)
        add_text(s, 2.95, y, 9.8, 1.05, [
            {"segs": [B(title, color=MAROON, size=15)], "space_after": 1},
            {"segs": [T(body)]},
        ], size=12.5)
        y += 1.2
    box(s, 2.15, 5.05, 10.65, 1.5, fill=GREY_LIGHT)
    add_text(s, 2.3, 5.12, 10.4, 1.38, [
        {"segs": [B("Acknowledgement", color=MAROON, size=13)], "space_after": 3},
        {"segs": [T(f"We thank our principal supervisor {SUPERVISOR}, our co-supervisors "),
                  T("[TO ADD]", color=RED, italic=True),
                  T(", and the academic and technical staff of the Department of Physics & Electronics, "
                    "University of Kelaniya. "),
                  T("[TO ADD: funders / equipment lenders]", color=RED, italic=True)]},
    ], size=12)
    set_notes(s, """Time 0:30  |  Presenter: K G H D Bandara  |  ILO 6

SCRIPT
- Three take-home points. First, what we built: a working IoT sensing and control node with cloud and dashboard. Second, what we found: humid indoor air makes low-cost PM sensors over-read by almost a factor of two, and our correction and baseline controller work as designed. Third, what comes next: calibration, forecasting and predictive fan and UV-C control, compared against the baseline.
- We thank our supervisors and the department's technical staff.
- Thank you. We are happy to take questions. (Move to the closing slide and stop at 6:00.)""")


def slide_closing(prs):
    s = prs.slides[7]
    set_notes(s, """The 6-minute viva starts now. Keep this slide on screen.
- Own contributions: Bandara (problem, objectives, summary), Nimsara (system design), Weerasekara (implementation), Bopage (testing and plan). [TO ADD: confirm each member's actual build contribution]
- Backup slides: type 9 then Enter for design details (pin map, equations, firmware flow); type 10 then Enter for extra results and data.
- Answer the question that was asked. If you do not know, say so, then explain how you would find out.""")


def slide_backup_design(prs):
    s = prs.slides[8]
    remove_hints(s)
    header_bar(s, 0.5, 1.2, 4.4, "ESP32 PIN MAP")
    rows = [
        ["Function", "GPIO"],
        ["I2C SDA / SCL (SPS30, SHT41, SGP41)", "21 / 22"],
        ["Fan PWM (25 kHz, 8-bit LEDC)", "25"],
        ["Fan tachometer (2 pulses/rev)", "26"],
        ["TFT SCK / MOSI (HSPI)", "14 / 13"],
        ["TFT CS / DC / RST", "33 / 32 / 4"],
        ["TFT backlight (PWM via Q1)", "27"],
        ["SD card CS (VSPI)", "5"],
        ["BOOT: 3 s = BLE setup", "0"],
    ]
    table(s, 0.5, 1.6, 4.4, rows, [3.2, 1.2], size=9.5, row_h=0.3)

    header_bar(s, 5.15, 1.2, 7.7, "KEY EQUATIONS")
    add_text(s, 5.15, 1.6, 7.7, 2.2, [
        {"segs": [B("Humidity growth factor: "), T("GF = 1 + κ · aw / (1 − aw),  κ = 0.15,  aw = min(RH, 98 %) / 100")],
         "space_after": 3},
        {"segs": [B("Corrected PM: "), T("PM_corr = PM_raw / GF   (applied to PM1, PM2.5, PM10)")], "space_after": 3},
        {"segs": [B("TVOC (WELL): "), T("TVOC [µg/m³] = (ln(501 − VOC index) − 6.24) × (−996.94)")], "space_after": 3},
        {"segs": [B("Fan stages: "), T("0 / 30 / 50 / 72 / 88 / 100 % duty; Stage 5 releases GPIO 25 (fan's own 5 V pull-up)")],
         "space_after": 3},
        {"segs": [B("AUTO rule: "), T("PM2.5 > 50 or VOC > 250 → S5;  > 25 or > 180 → S3;  > 9 or > 130 → S2;  else S1")],
         "space_after": 3},
        {"segs": [B("Planned UV dose: "), T("D = E · t_res,  t_res = V_chamber / Q_fan  (to be characterised)")]},
    ], size=10.5)

    header_bar(s, 5.15, 3.95, 7.7, "FIRMWARE LOOP")
    add_text(s, 5.15, 4.33, 7.7, 1.4, [
        {"segs": [T("Boot → TFT intro → BLE provisioning (if no Wi-Fi) → Wi-Fi + shut down BLE → SPS30 fan clean (12 s) "
                    "→ SGP41 conditioning (10 s) → every 1 s: SGP41 tick; every 5 s: read sensors → RH correction "
                    "→ AQI/TVOC → AUTO stage → TFT partial redraw → SD log → Firebase live PUT; every 60 s: history POST; "
                    "every 1.5 s: poll /control.")]},
    ], size=10.5)
    asset_or_placeholder(s, "pcb", 0.5, 4.45, 4.4, 2.2, "PCB layout (EasyEDA)")
    set_notes(s, "Hidden backup slide. Open in the viva by typing 9 and pressing Enter. Source: ESP32/main_code/main_code.ino and display_ui.h on branch New_feature_added.")


def slide_backup_results(prs):
    s = prs.slides[9]
    remove_hints(s)
    picture(s, FIG / "backup_growth_factor.png", 0.45, 1.15, w=4.15)
    picture(s, FIG / "backup_tvoc_temp.png", 4.62, 1.15, w=4.15)
    picture(s, FIG / "backup_outliers.png", 8.8, 1.15, w=4.1)
    r, c, h = S["pm25_raw"], S["pm25_corrected"], S["rh"]
    rows = [
        ["Quantity (unit AERIS-C0B7, n)", "Mean ± SD", "Median", "Min – Max"],
        [f"PM2.5 raw, µg/m³ ({r['n']})", f"{r['mean']:.1f} ± {r['sd']:.1f}", f"{r['median']:.1f}", f"{r['min']:.1f} – {r['max']:.1f}"],
        [f"PM2.5 RH-corrected, µg/m³ ({c['n']})", f"{c['mean']:.1f} ± {c['sd']:.1f}", f"{c['median']:.1f}", f"{c['min']:.1f} – {c['max']:.1f}"],
        [f"Relative humidity, % ({h['n']})", f"{h['mean']:.1f} ± {h['sd']:.1f}", f"{h['median']:.1f}", f"{h['min']:.1f} – {h['max']:.1f}"],
        [f"Growth factor GF ({S['gf']['n']})", f"{S['gf']['mean']:.2f} ± {S['gf']['sd']:.2f}", f"{S['gf']['median']:.2f}", f"{S['gf']['min']:.2f} – {S['gf']['max']:.2f}"],
        ["PM sensor availability", f"{S['pm_availability_pct']:.1f} % of records", "", ""],
    ]
    table(s, 0.5, 3.75, 8.2, rows, [3.4, 1.8, 1.2, 1.8], size=10, row_h=0.3)
    add_text(s, 8.9, 3.75, 3.95, 2.8, [
        {"segs": [B("Notes", color=MAROON)], "space_after": 3},
        {"segs": [T("Early bench unit AERIS-8405 logged values above the SPS30's 1000 µg/m³ range, so the dataset needs "
                    "range and outlier filtering before modelling.")], "bullet": True, "space_after": 3},
        {"segs": [T(f"Data source: Firebase RTDB /devices/*/history ({S['all_devices_records']:,} records, 3 units); "
                    "regenerate with fetch_firebase_data.py + make_figures.py.")], "bullet": True},
    ], size=10)
    set_notes(s, "Hidden backup slide. Open in the viva by typing 10 and pressing Enter. All values computed by presentation/make_figures.py from data/history.csv.")


def main():
    prs = Presentation(str(TEMPLATE))
    slide_title(prs)
    slide_problem(prs)
    slide_design(prs)
    slide_implementation(prs)
    slide_results(prs)
    slide_plan(prs)
    slide_summary(prs)
    slide_closing(prs)
    slide_backup_design(prs)
    slide_backup_results(prs)
    delete_slide(prs, 10)  # hidden Presenter Guide
    prs.save(str(OUTPUT))
    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()
