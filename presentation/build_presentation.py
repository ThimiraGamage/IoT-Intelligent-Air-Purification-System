"""Build BECS_First_Progress_Presentation_Group.pptx (6-minute talk, max 10 slides).

If the output deck already exists it is updated in place, so edits made by hand in PowerPoint
(member photos, title slide, slide order, title-slide notes) are kept. Only the shapes this
script generated (named gen_*) are replaced; anything else you add by hand stays.
Without an existing deck, the official template is filled from scratch.

Run make_figures.py first. Drop real photos/videos into assets/ (see ASSETS) and re-run to
replace the matching [TO ADD] placeholders.
"""
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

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
CO_SUPERVISORS = ["Dr. J A Seneviratne", "Dr. P L A K Piyumal"]

ASSETS = {
    "hardware": "Photo of the assembled sensor node / fans",
    "tft": "Photo of the 2.8\" TFT running",
    "dashboard": "OxyNest web app screenshot (live data)",
    "schematic": "Main board schematic (EasyEDA)",
}
IMAGE_EXT = (".png", ".jpg", ".jpeg")

TITLES = {
    "problem": "PROBLEM, GAP AND OBJECTIVES",
    "design": "SYSTEM DESIGN",
    "implementation": "IMPLEMENTATION PROGRESS",
    "results": "TESTING AND RESULTS",
    "plan": "PLAN FOR SEMESTER 2",
    "summary": "SUMMARY AND ACKNOWLEDGEMENT",
    "backup_results": "BACKUP: RESULTS AND DATA",
    "backup_design": "BACKUP: DESIGN DETAILS",
}
TEMPLATE_SHAPES = {"Subtitle 2", "Slide Number Placeholder 3", "TextBox 4", "Picture 5", "Group 6", "Picture 1"}
BACKUP_SHAPES = {"Subtitle 2", "Slide Number Placeholder 3"}
GEN = "gen_"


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


def TODO(text, **kw):
    return (f"[TO ADD: {text}]", dict(color=RED, italic=True, **kw))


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


def header_bar(slide, x, y, w, text, color=MAROON, size=12):
    shp = box(slide, x, y, w, 0.32, fill=color, radius=False)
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
    for side in ("left", "right"):
        setattr(tf, f"margin_{side}", Inches(0.04))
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


def asset_or_placeholder(slide, name, x, y, w, h, caption=None, size=9):
    path = find_asset(name)
    cap_h = 0.25 if caption else 0
    if path:
        picture_fit(slide, path, x, y, w, h - cap_h)
    else:
        placeholder(slide, x, y, w, h - cap_h, ASSETS[name], size=size)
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
            cell.margin_top = cell.margin_bottom = Inches(0.02)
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
    color = {"Done": GREEN, "In progress": AMBER, "Planned": RED}[text]
    return [(text, {"bold": True, "color": color})]


def ok(text):
    return [(text, {"color": GREEN, "bold": True})]


# ------------------------------------------------------------- slide helpers

def slide_title_text(slide):
    for shp in slide.shapes:
        if shp.name == "Subtitle 2" and shp.has_text_frame:
            return shp.text_frame.text.strip()
    return ""


def find_slide(prs, key):
    for s in prs.slides:
        if slide_title_text(s) == TITLES[key]:
            return s
    raise LookupError(TITLES[key])


def strip_generated(slide, backup=False):
    """Remove shapes from earlier builds. Decks from before gen_ naming are cleaned by keep-list once."""
    keep = BACKUP_SHAPES if backup else TEMPLATE_SHAPES
    migrated = any(shp.name.startswith(GEN) for shp in slide.shapes)
    for shp in list(slide.shapes):
        legacy = not migrated and shp.name not in keep and shp.name != "Template hint"
        if shp.name.startswith(GEN) or shp.name == "Template hint" or legacy:
            shp._element.getparent().remove(shp._element)


def tag_generated(slide, before):
    for shp in slide.shapes:
        if shp.shape_id not in before:
            shp.name = GEN + shp.name


def set_presenter(slide, key):
    name, number = MEMBERS[key]
    for shp in slide.shapes:
        targets = shp.shapes if shp.shape_type == 6 else [shp]
        for t in targets:
            if t.has_text_frame and "EC/20" in t.text_frame.text:
                t.text_frame.word_wrap = False
                paras = t.text_frame.paragraphs
                set_runs(paras[0], name)
                set_runs(paras[1], number)


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def delete_slide(prs, index):
    sldIdLst = prs.slides._sldIdLst
    sldId = sldIdLst[index]
    prs.part.drop_rel(sldId.rId)
    sldIdLst.remove(sldId)


def build(prs, key, presenter, fn, backup=False):
    s = find_slide(prs, key)
    strip_generated(s, backup)
    if presenter:
        set_presenter(s, presenter)
    before = {shp.shape_id for shp in s.shapes}
    fn(s)
    tag_generated(s, before)


# ------------------------------------------------------------------- slides

def fill_title_from_template(prs):
    s = prs.slides[0]
    for shp in s.shapes:
        if shp.has_text_frame and "Principal Supervisor" in shp.text_frame.text:
            paras = shp.text_frame.paragraphs
            runs = paras[1].runs
            runs[0].text = SUPERVISOR
            runs[2].text = CO_SUPERVISORS[0]
            set_runs(paras[2], "\t\t\t\t\t\t\t" + CO_SUPERVISORS[1])
    set_notes(s, RUN_SHEET)


RUN_SHEET = """RUN SHEET: 6-minute presentation + 6-minute viva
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
Good morning. We are presenting "Design and Development of an IoT-Based Intelligent Air Monitoring and Purification System", our OxyNest prototype. Our team is Bandara, Nimsara, Weerasekara and Bopage, supervised by Dr. W G C Kumarage. I will start with the problem and our objectives."""


def problem(s):
    raw, cor = S["pm25_raw"]["mean"], S["pm25_corrected"]["mean"]
    gf = raw / cor

    header_bar(s, 2.05, 1.18, 5.0, "THE PROBLEM")
    add_text(s, 2.05, 1.53, 5.0, 2.3, [
        {"segs": [B("Humidity bias: ", color=MAROON),
                  T("optical PM sensors over-read 30–100 %+ at 70–95 % RH (Sri Lanka). Our run: "),
                  B(f"{S['rh']['mean']:.0f} % RH → raw PM2.5 {gf:.1f}×", color=MAROON),
                  T(f" corrected ({raw:.1f} vs {cor:.1f} µg/m³).")], "bullet": True, "space_after": 3},
        {"segs": [B("PM-only sensing: ", color=MAROON), T("VOC / NOx from cooking, cleaning and traffic ignored.")],
         "bullet": True, "space_after": 3},
        {"segs": [B("Discrete fans: ", color=MAROON), T("fixed 3-speed jumps are noisy and waste energy.")],
         "bullet": True, "space_after": 3},
        {"segs": [B("Reactive, app-locked: ", color=MAROON),
                  T("threshold switching; iOS blocks Web Bluetooth; no offline log or sharing.")], "bullet": True},
    ], size=10.5)

    header_bar(s, 0.5, 3.35, 6.55, "RESEARCH GAP")
    add_text(s, 0.5, 3.7, 6.55, 1.55, [
        {"segs": [T("Data-driven purifier control saves energy while holding PM2.5 "), T("[1]", color=MAROON),
                  T("; UVGI output optimised for changing conditions "), T("[2]", color=MAROON),
                  T("; low-cost PM sensors need RH correction "), T("[3]", color=MAROON), T(".")],
         "space_after": 4},
        {"segs": [B("Gap: ", color=MAROON),
                  T("no low-cost platform combines RH-corrected multi-pollutant sensing, continuous fan control, "
                    "prediction and airflow-aware UV-C dose control, tested together.")]},
    ], size=10.5)
    add_text(s, 0.5, 4.75, 6.55, 0.8, [
        {"segs": [B("Changed since proposal: ", color=MAROON),
                  T("PMS7003 → SPS30; SCD41 + BME680/SGP30 → SHT41 + SGP41 on one I2C bus; CO₂ not fitted; "
                    "dual fans with continuous control.")]},
        {"segs": [TODO("full IEEE references [1]–[3]", size=9)]},
    ], size=9.5)

    header_bar(s, 7.25, 1.18, 5.6, "MEASURABLE SPECIFICATIONS")
    rows = [
        ["Parameter", "Target", "Semester 1 result"],
        ["Particulate", "PM1/2.5/4/10 + size", ok("SPS30, 12 s auto-clean")],
        ["Humidity bias", "Continuous, RH ≤ 98 %", ok("κ-Köhler κ = 0.15")],
        ["Gases", "VOC, WELL TVOC, NOx", ok("SGP41, 1 Hz, compensated")],
        ["Temp / RH", "±0.2 °C, ±1.8 % RH", ok("SHT41")],
        ["AQI", "US EPA 2024", ok("Same on ESP32 + web")],
        ["Fans", "Dual 25 kHz, soft ramp", ok("0–100 % in 2 s")],
        ["Cloud latency", "Control ≤ 2 s", ok("≈ 1.5 s")],
        ["Offline", "Local log + AUTO", ok("microSD CSV")],
        ["Setup", "Android, PC, iPhone", ok("BLE + SoftAP portal")],
    ]
    table(s, 7.25, 1.55, 5.6, rows, [1.35, 1.95, 2.3], size=9.5, row_h=0.36)
    add_text(s, 7.25, 5.25, 5.6, 1.4, [
        {"segs": [B("Research objectives (concept note): ", color=MAROON),
                  T("O1 calibrated node · O2 Random Forest vs LSTM forecast · O3 filter + carbon + interlocked "
                    "UV-C purifier · O4 fan + UV-C dose controller · O5 compare with threshold control.")],
         "space_after": 2},
        {"segs": [T("O1 hardware and O5 dashboard done; calibration, O2–O4 in Semester 2.", italic=True)]},
    ], size=9.5)

    set_notes(s, f"""Time 1:00  |  Presenter: K G H D Bandara  |  ILO 1-2

SCRIPT
- Four problems. First, low-cost optical PM sensors over-read badly in humid air, because particles absorb water and swell. Our own overnight run at about {S['rh']['mean']:.0f} percent humidity read {gf:.1f} times the corrected value.
- Second, most purifiers only measure PM and ignore VOCs and NOx. Third, fixed three-speed fans jump between noisy and weak. Fourth, they are reactive and app-locked: iPhones block Web Bluetooth, and there is no offline logging or sharing.
- Gap: earlier work looks at data-driven control, UV-C optimisation and sensor humidity correction separately. No low-cost platform brings them together and tests them together.
- The table shows our measurable specifications. Every Semester 1 target is met on the prototype electronics.
- The research objectives from the concept note are listed underneath: forecasting, the UV-C dose controller and the comparison with threshold control are Semester 2 work.
- Change since the proposal: we moved to Sensirion sensors on one I2C bus and to two continuously controlled fans.""")


def design(s):
    picture(s, FIG / "block_diagram.png", 2.05, 1.08, w=10.8)
    cards = [
        ("Sensirion I2C sensors",
         "SPS30 vs PMS5003 / GP2Y (no size bins, fouling); SGP41 vs MQ-135 (analog drift); SHT41 vs DHT22 "
         "(±2–5 % RH). Two pins, CRC-8; SHT41 compensates SGP41. HSPI TFT and VSPI SD kept apart."),
        ("κ-Köhler correction: calc vs spec",
         "GF = 1 + 0.15·aw/(1−aw). At 80 % RH: GF = 1.60, so a raw 32.0 µg/m³ becomes 20.0 µg/m³ "
         "(EPA AQI 71, Moderate). Logged GF follows the model (backup slide 9)."),
        ("Continuous dual-fan control",
         "D = max(D_PM, D_VOC), 25–100 %, with D_PM = 25 % + 75 %·min(1, (PM2.5 − 5)/50). "
         "Ramp 2 %/40 ms (0→100 % in 2 s), 25 kHz PWM; pins float at 100 % for full RPM."),
    ]
    w, y = 3.55, 5.22
    for i, (title, body) in enumerate(cards):
        x = 1.95 + i * (w + 0.1)
        box(s, x, y, w, 1.43, fill=GREY_LIGHT)
        add_text(s, x + 0.07, y + 0.03, w - 0.14, 1.38, [
            {"segs": [B(title, color=MAROON, size=11.5)], "space_after": 2},
            {"segs": [T(body)]},
        ], size=9)
    set_notes(s, """Time 1:10  |  Presenter: H.G.T. Nimsara  |  ILO 3

SCRIPT
- Block diagram: three Sensirion sensors share one I2C bus to the ESP32. The ESP32 corrects humidity bias, computes the US EPA 2024 AQI and WELL TVOC, and runs the continuous AUTO control. It drives two 12 V four-wire fans with 25 kHz PWM, reads their tachometers, draws the TFT on HSPI and logs to microSD on VSPI. Over a persistent TLS connection it sends live data every 5 s and history every 60 s, and polls control commands every 1.5 s from the OxyNest web app.
- Choice 1: Sensirion digital sensors instead of PMS5003, MQ-135 or DHT22, which are noisy, drift, and have no size bins or compensation. Two pins and CRC-8 checks.
- Choice 2, with a calculation against the specification: the kappa-Koehler growth factor. At 80 percent humidity GF is 1.6, so a raw 32 becomes 20 micrograms per cubic metre, which is AQI 71, Moderate. The logged growth factor follows the model on backup slide 9.
- Choice 3: continuous fan control. Duty is the larger of the PM and VOC curves, between 25 and 100 percent, ramped 2 percent every 40 ms. At 100 percent we release the pin so the fan's own 5 V pull-up gives true full speed.

VIVA PREP: why kappa = 0.15 (mixed urban aerosol range 0.15-0.3, conservative); why clamp RH at 98 %; why 25 kHz (Intel 4-wire spec, above hearing); star ground for the 0.8 A fan current; HSPI vs VSPI contention.""")


def implementation(s):
    rows = [
        ["Semester 1 work package", "Status", "Evidence"],
        ["SHT41 + SPS30 + SGP41; κ-Köhler, EPA AQI, WELL TVOC", status("Done"), "Live bench + Firebase"],
        ["2.8\" TFT UI, zero-flicker partial redraw", status("Done"), "display_ui.h"],
        ["Dual 25 kHz PWM fans, continuous AUTO, tach", status("Done"), "GPIO 25/26, 17/16"],
        ["microSD CSV logger (offline operation)", status("Done"), "/air_quality_log.csv"],
        ["Firebase + OxyNest React/TS web app, sharing", status("Done"), "58/58 tests, hosted"],
        ["BLE + iPhone SoftAP Wi-Fi setup", status("Done"), "OxyNest-Setup-XXXX"],
        ["Main board schematic; PCB layout", status("In progress"), "Schematic, right"],
        ["HEPA + carbon enclosure, UV-C interlock", status("Planned"), "Semester 2"],
        ["Reference calibration, RF / LSTM models", status("Planned"), "Semester 2"],
    ]
    table(s, 2.25, 1.18, 6.0, rows, [3.55, 1.0, 1.45], size=9.5, row_h=0.345)
    add_text(s, 0.5, 4.75, 7.75, 1.9, [
        {"segs": [B("Problem solved: ", color=MAROON),
                  T("Firebase HTTPS uploads failed (\"connection refused\") because Bluetooth and the TLS handshake "
                    "did not both fit in ESP32 heap. Fix: BLE and SoftAP shut down once Wi-Fi connects; hold BOOT "
                    "3 s to re-enter setup. Uploads have been stable since.")], "space_after": 6},
        {"segs": [B("Demo (30 s): ", color=MAROON),
                  T("live TFT + web app, then change the fan speed remotely and watch both fans ramp.  "),
                  TODO("assets/demo.mp4 as backup video")]},
    ], size=10.5)

    x0, y0, cw = 8.45, 1.18, 1.43
    for i, (name, cap) in enumerate([("hardware", "Sensor node"), ("tft", "TFT display"),
                                     ("dashboard", "Web app")]):
        asset_or_placeholder(s, name, x0 + i * (cw + 0.06), y0, cw, 1.45, cap, size=8)
    asset_or_placeholder(s, "schematic", x0, 2.72, 4.41, 3.15)
    add_text(s, x0, 5.88, 4.41, 0.6, [
        "Main board schematic (Sensor v1.0, EasyEDA): 15 V input with battery backup, 12 V / 5 V rails, "
        "IRLZ44N MOSFET drivers for fan and UV-C, ADS1115 ADC.",
    ], size=8.5, align=PP_ALIGN.CENTER)
    demo = find_asset("demo", (".mp4", ".mov"))
    if demo:
        poster = find_asset("hardware") or FIG / "block_diagram.png"
        s.shapes.add_movie(str(demo), Inches(x0), Inches(y0), Inches(4.41), Inches(1.45),
                           poster_frame_image=str(poster), mime_type="video/mp4")
    set_notes(s, """Time 1:20  |  Presenter: W M P Weerasekara  |  ILO 3

SCRIPT
- Everything marked Done is real hardware and software, not simulation: the three Sensirion sensors with the correction, AQI and TVOC maths; the zero-flicker TFT; two 25 kHz PWM fans with continuous AUTO and tachometers; offline microSD logging; the Firebase back end and OxyNest web app with account sharing (58 of 58 tests pass); and Wi-Fi setup by Bluetooth or an iPhone SoftAP portal.
- In progress: the main board. The schematic on the right has a 15 V input with battery backup, 12 V and 5 V rails, MOSFET drivers for the fans and the UV-C stage, and an ADS1115 ADC. The PCB layout is next.
- Planned for Semester 2: the HEPA and carbon enclosure, the UV-C interlock, reference calibration and the forecasting models.
- One problem we solved: HTTPS uploads failed because Bluetooth and the TLS handshake did not both fit in memory. We now shut down BLE and SoftAP once Wi-Fi connects.
- Demo, 30 seconds: live readings on the TFT and the web app, then change the fan speed remotely. Keep the recorded video ready in case the live demo fails.""")


def results(s):
    add_text(s, 2.05, 1.08, 10.8, 0.62, [
        {"segs": [B("Test plan: ", color=MAROON),
                  T(f"bench verification of every sub-system, plus a {S['span_h']:.1f}-h overnight indoor run "
                    f"({S['start'][8:10]}–{S['end'][8:10]} Dec, 1 sample/min to Firebase). All results are "
                    "measured; no reference instrument yet.")]},
    ], size=10.5)
    picture_fit(s, FIG / "results_pm25.png", 0.4, 1.72, 6.0, 3.3)
    rows = [
        ["Sub-system test", "Result"],
        ["Firmware build (ESP32 core 3.3.12)", ok("Pass: 62 % flash, 21 % RAM")],
        ["Live I2C sensors (9 readings)", ok("Pass: T, RH, PM×4, TPS, VOC, NOx")],
        ["Dual fans: 25 kHz ramp + Turbo float", ok("Pass: smooth 0–100 %, full RPM")],
        ["App → Firebase → ESP32 (7 controls)", ok("Pass: ≈ 1.5 s response")],
        ["Web app: tsc, ESLint, Vitest, build", ok("Pass: 58/58 tests, 0 errors")],
        ["BLE + iPhone SoftAP setup, sharing", ok("Pass: verified")],
        ["TFT partial redraw", ok("Pass: no lag or flicker")],
    ]
    table(s, 6.6, 1.78, 6.25, rows, [3.2, 3.05], size=9.5, row_h=0.39)
    rows = [
        ["Logged-data check", "Specification", "Measured result", "Verdict"],
        ["Data delivery (60 s history)", f"{int(S['span_h'] * 60) + 1} samples expected",
         f"{S['timestamped']} received ({S['completeness_pct']:.1f} %)",
         [("Partial: Wi-Fi gaps", {"bold": True, "color": AMBER})]],
        ["RH correction", "GF per κ = 0.15 model",
         f"Mean GF {S['gf']['mean']:.2f}: PM2.5 {S['pm25_raw']['mean']:.1f} → {S['pm25_corrected']['mean']:.1f} µg/m³ "
         f"(−{S['pm25_reduction_pct']:.0f} %)", ok("Meets")],
        ["AUTO control law", "Duty follows the rule",
         f"Staged: {S['auto_agree_pct']:.0f} % of {S['auto_checked']}; continuous: "
         f"{round(S['continuous_agree_pct'] * S['continuous_checked'] / 100)}/{S['continuous_checked']} within ±2 %",
         ok("Meets")],
        ["Accuracy vs reference", "R², RMSE vs reference meter", "Not measured yet",
         [("Semester 2", {"bold": True, "color": RED})]],
    ]
    table(s, 0.5, 5.12, 12.35, rows, [2.45, 2.75, 5.15, 2.0], size=9.5, row_h=0.3)
    set_notes(s, f"""Time 0:55  |  Presenter: T.B. Bopage  |  ILO 4

SCRIPT
- Test plan: we verified every sub-system on the bench, and ran one unit indoors overnight for {S['span_h']:.1f} hours, logging one sample a minute to Firebase. Everything here is measured.
- Bench results, right: the firmware uses 62 percent of flash and 21 percent of RAM; all nine sensor readings are live; both fans ramp smoothly to true full speed; app commands reach the ESP32 in about 1.5 seconds; and the web app passes 58 of 58 tests.
- Graph, left: humidity stayed around {S['rh']['mean']:.0f} percent, so the correction lowered mean PM2.5 from {S['pm25_raw']['mean']:.1f} to {S['pm25_corrected']['mean']:.1f} micrograms per cubic metre, minus {S['pm25_reduction_pct']:.0f} percent. That is still above the WHO guideline of 15.
- The AUTO controller followed its rule on every staged sample, and after the firmware upgrade at {S['continuous_switch'][11:]} the continuous law was within 2 percent on {round(S['continuous_agree_pct'] * S['continuous_checked'] / 100)} of {S['continuous_checked']} samples.
- Data delivery was {S['completeness_pct']:.1f} percent because of Wi-Fi gaps, which is why we also log to microSD.
- Without a reference meter we cannot yet claim accuracy; that is the first Semester 2 test.

Uncertainty: corrected PM2.5 = {S['pm25_corrected']['mean']:.1f} ± {S['pm25_corrected']['sd']:.1f} µg/m³ (mean ± SD, n = {S['pm25_corrected']['n']}). The AUTO graph and more data are on backup slide 9.""")


def plan(s):
    add_text(s, 2.05, 1.1, 6.0, 0.6, [
        {"segs": [B("Roadmap: ", color=MAROON),
                  T("build the purifier, calibrate, validate CADR, then predictive control (concept note).")]},
    ], size=10.5)
    picture_fit(s, FIG / "gantt_sem2.png", 0.35, 1.8, 7.75, 3.95)
    add_text(s, 0.45, 5.45, 7.5, 0.5, [
        {"segs": [TODO("M1–M5 dates and task owners")]},
    ], size=10)

    header_bar(s, 8.25, 1.18, 4.6, "TOP RISKS")
    rows = [
        ["Risk", "Mitigation"],
        ["No reference PM meter", [TODO("dept. / borrowed meter", size=9),
                                   T("; else co-locate with a public station", size=9)]],
        ["Too little clean data for LSTM", "microSD backup log, outlier filter, log on 3 units now"],
        ["UV-C exposure, 12 V faults", "Reed-switch interlock cuts UV-C; star ground isolates fan current"],
    ]
    table(s, 8.25, 1.53, 4.6, rows, [1.6, 3.0], size=9, row_h=0.58)

    header_bar(s, 8.25, 3.98, 4.6, "BUDGET (LKR)")
    add_text(s, 8.25, 4.33, 4.6, 0.95, [
        {"segs": [T("Allocated: Sem 1 130,000 · Sem 2 85,000")], "space_after": 2},
        {"segs": [T("Spent: "), TODO(""), T("  ·  Remaining: "), TODO("")], "space_after": 2},
        {"segs": [T("Still to buy: HEPA + carbon filter, UV-C lamp, "), TODO("other items")]},
    ], size=10)
    add_text(s, 8.25, 5.3, 4.6, 1.35, [
        {"segs": [B("Ethics & safety: ", color=MAROON),
                  T("12 V fan supply isolated from ESP32 rails; UV-C hardware interlock; dashboard labelled as a "
                    "monitor, not a certified alarm; Firebase Auth per user; Wi-Fi passwords stay in ESP32 NVS.")]},
    ], size=9.5)
    set_notes(s, """Time 0:45  |  Presenter: T.B. Bopage  |  ILO 5

SCRIPT
- Semester 2 has four milestones. First we build the HEPA and activated-carbon enclosure with airflow ducting, and the UV-C interlock with its MOSFET power stage. Then we co-locate with a reference meter at low, medium and high humidity and report R-squared and RMSE before and after the kappa correction. Next come sealed-chamber decay tests to extract CADR and ACH, with noise in dBA and power in watts across fan speeds. In parallel we train the Random Forest and LSTM forecasts and build the predictive fan and UV-C dose controller, compared against our AUTO baseline. The dissertation runs from month 3.
- Top risks: no reference meter, too little clean data, and UV-C or 12 V safety. Mitigations are on the slide.
- Budget: LKR 130,000 for Semester 1 and 85,000 for Semester 2. [TO ADD: spent and remaining.]
- Safety and ethics: the 12 V fan supply is isolated with a star ground, the UV-C stage has a hardware interlock, the dashboard is labelled as a monitor and not a certified alarm, and Wi-Fi credentials stay on the device.""")


def summary(s):
    points = [
        ("1", "Built",
         "OxyNest prototype electronics: three Sensirion sensors with κ-Köhler / EPA 2024 / WELL maths, zero-flicker "
         "TFT, dual 25 kHz fans with continuous AUTO, microSD logging, BLE + iPhone setup and a Firebase web app "
         "with sharing (58/58 tests)."),
        ("2", "Found",
         f"Humid indoor air ({S['rh']['mean']:.0f} % RH) makes low-cost PM2.5 read "
         f"{S['pm25_raw']['mean'] / S['pm25_corrected']['mean']:.1f}× too high; the correction and both AUTO "
         "controllers behave as designed."),
        ("3", "Next",
         "HEPA + carbon enclosure and UV-C interlock, reference calibration (R², RMSE), chamber CADR, noise and "
         "power tests, then RF / LSTM predictive control against the AUTO baseline."),
    ]
    y = 1.25
    for num, title, body in points:
        circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(2.15), Inches(y + 0.1), Inches(0.62), Inches(0.62))
        circ.fill.solid()
        circ.fill.fore_color.rgb = MAROON
        circ.line.fill.background()
        circ.shadow.inherit = False
        p = circ.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = num
        style_run(r, size=20, bold=True, color=WHITE)
        add_text(s, 2.95, y, 9.85, 1.15, [
            {"segs": [B(title, color=MAROON, size=15)], "space_after": 1},
            {"segs": [T(body)]},
        ], size=12)
        y += 1.25
    box(s, 2.15, 5.1, 10.65, 1.45, fill=GREY_LIGHT)
    add_text(s, 2.3, 5.17, 10.4, 1.33, [
        {"segs": [B("Acknowledgement", color=MAROON, size=13)], "space_after": 3},
        {"segs": [T(f"We thank our principal supervisor {SUPERVISOR}, our co-supervisors "
                    f"{CO_SUPERVISORS[0]} and {CO_SUPERVISORS[1]}, and the academic and technical staff of the "
                    "Department of Physics & Electronics, University of Kelaniya. "),
                  TODO("funders / equipment lenders")]},
    ], size=12)
    set_notes(s, """Time 0:30  |  Presenter: K G H D Bandara  |  ILO 6

SCRIPT
- Three take-home points. What we built: the complete OxyNest electronics and software. What we found: humid air makes cheap PM sensors over-read by almost a factor of two, and our correction and control behave as designed. What comes next: the physical purifier, calibration, CADR testing and predictive control.
- We thank our supervisors, Dr. Kumarage, Dr. Seneviratne and Dr. Piyumal, and the department's technical staff.
- Thank you. We are happy to take questions. (Move to the closing slide and stop at 6:00.)""")


def backup_results(s):
    picture_fit(s, FIG / "backup_growth_factor.png", 0.45, 1.12, 4.1, 2.55)
    picture_fit(s, FIG / "results_auto_fan.png", 4.62, 1.12, 4.1, 2.55)
    picture_fit(s, FIG / "backup_outliers.png", 8.8, 1.12, 4.1, 2.55)
    r, c, h = S["pm25_raw"], S["pm25_corrected"], S["rh"]
    rows = [
        ["Quantity (unit AERIS-C0B7, n)", "Mean ± SD", "Median", "Min – Max"],
        [f"PM2.5 raw, µg/m³ ({r['n']})", f"{r['mean']:.1f} ± {r['sd']:.1f}", f"{r['median']:.1f}", f"{r['min']:.1f} – {r['max']:.1f}"],
        [f"PM2.5 RH-corrected, µg/m³ ({c['n']})", f"{c['mean']:.1f} ± {c['sd']:.1f}", f"{c['median']:.1f}", f"{c['min']:.1f} – {c['max']:.1f}"],
        [f"Relative humidity, % ({h['n']})", f"{h['mean']:.1f} ± {h['sd']:.1f}", f"{h['median']:.1f}", f"{h['min']:.1f} – {h['max']:.1f}"],
        [f"Growth factor GF ({S['gf']['n']})", f"{S['gf']['mean']:.2f} ± {S['gf']['sd']:.2f}", f"{S['gf']['median']:.2f}", f"{S['gf']['min']:.2f} – {S['gf']['max']:.2f}"],
        ["Continuous AUTO |duty error|", f"{S['continuous_mean_abs_err']:.1f} % mean", "", f"n = {S['continuous_checked']}"],
        ["PM sensor availability", f"{S['pm_availability_pct']:.1f} % of records", "", ""],
    ]
    table(s, 0.5, 3.8, 8.2, rows, [3.4, 1.8, 1.2, 1.8], size=10, row_h=0.3)
    add_text(s, 8.9, 3.8, 3.95, 2.8, [
        {"segs": [B("Notes", color=MAROON)], "space_after": 3},
        {"segs": [T(f"Continuous AUTO firmware started at {S['continuous_switch'][11:]} on 19 Dec; earlier "
                    "samples use the staged 30/50/72/100 % rule.")], "bullet": True, "space_after": 3},
        {"segs": [T("Early bench unit AERIS-8405 logged values above the SPS30's 1000 µg/m³ range: the dataset "
                    "needs outlier filtering before modelling.")], "bullet": True, "space_after": 3},
        {"segs": [T(f"Source: Firebase /devices/*/history ({S['all_devices_records']:,} records, 3 units).")],
         "bullet": True},
    ], size=9.5)
    set_notes(s, "Hidden backup slide. Open in the viva by typing 9 and pressing Enter. All values computed by presentation/make_figures.py from data/history.csv.")


def backup_design(s):
    header_bar(s, 0.5, 1.12, 4.4, "ESP32 PIN MAP")
    rows = [
        ["Function", "GPIO"],
        ["I2C SDA / SCL (sensors, 100 kHz)", "21 / 22"],
        ["TFT CS / DC / RST (HSPI)", "33 / 32 / 4"],
        ["TFT MOSI / SCK / LED", "13 / 14 / 27"],
        ["SD CS / SCK / MISO / MOSI (VSPI)", "5 / 18 / 19 / 23"],
        ["Fan 1 / Fan 2 PWM (25 kHz)", "25 / 26"],
        ["Fan 1 / Fan 2 tach", "17 / 16"],
        ["BOOT: 3 s = Wi-Fi setup", "0"],
    ]
    table(s, 0.5, 1.47, 4.4, rows, [2.9, 1.5], size=9.5, row_h=0.29)
    asset_or_placeholder(s, "schematic", 0.5, 3.92, 4.4, 2.75, size=9)

    header_bar(s, 5.15, 1.12, 7.7, "KEY EQUATIONS")
    add_text(s, 5.15, 1.47, 7.7, 3.3, [
        {"segs": [B("RH growth: "), T("GF = 1 + 0.15·aw/(1 − aw), aw = min(RH, 98 %)/100;  PM_corr = PM_raw / GF")],
         "space_after": 2},
        {"segs": [B("TVOC (WELL): "), T("TVOC = max(0, (ln(501 − I_VOC) − 6.24)·(−996.94)) µg/m³")], "space_after": 2},
        {"segs": [B("EPA 2024 AQI: "), T("I = (I_hi − I_lo)/(BP_hi − BP_lo)·(C − BP_lo) + I_lo; PM2.5 breakpoints "
                                         "9.0 / 35.4 / 55.4 / 125.4 / 225.4")], "space_after": 2},
        {"segs": [B("AUTO law: "), T("D = max(D_PM, D_VOC); D_PM = 25 + 75·min(1, (PM − 5)/50); "
                                     "D_VOC = 25 + 75·min(1, (I_VOC − 100)/180)")], "space_after": 2},
        {"segs": [B("Soft ramp: "), T("D[k] = D[k−1] + clamp(D* − D[k−1], ±2 %) every 40 ms")], "space_after": 2},
        {"segs": [B("Fan speed: "), T("RPM = N_pulses·30 000 / Δt_ms (2 pulses/rev, Δt = 2 s)")], "space_after": 2},
        {"segs": [B("Hysteresis: "), T("rule boost at C > C_th, back to AUTO at C ≤ 0.75·C_th")], "space_after": 2},
        {"segs": [B("Sem 2 CADR: "), T("C(t) = C_bg + (C0 − C_bg)e^(−kt); CADR = V(k_purifier − k_nat); "
                                       "ACH = CADR/V")]},
    ], size=9.5)

    header_bar(s, 5.15, 3.75, 7.7, "FIRMWARE LOOP")
    add_text(s, 5.15, 4.1, 7.7, 1.45, [
        {"segs": [T("Boot → TFT intro → BLE + SoftAP setup if no Wi-Fi → Wi-Fi, BLE/SoftAP off → SPS30 clean (12 s), "
                    "SGP41 conditioning (10 s) → every 1 s: SGP41 tick; every 5 s: sensors → RH correction → AQI/TVOC "
                    "→ AUTO target → TFT partial redraw → SD log → Firebase /live; every 40 ms: fan ramp; "
                    "every 1.5 s: poll /control; every 60 s: /history.")]},
    ], size=9.5)
    set_notes(s, "Hidden backup slide. Open in the viva by typing 10 and pressing Enter. Sources: ESP32/main_code (branch New_feature_added) and PROGRESS_PRESENTATION_GUIDE.pdf.")


def closing(prs):
    set_notes(prs.slides[7], """The 6-minute viva starts now. Keep this slide on screen.
- Own contributions: Bandara (problem, objectives, summary), Nimsara (system design), Weerasekara (implementation), Bopage (testing and plan). [TO ADD: confirm each member's actual build contribution]
- Backup slides: type 9 then Enter for results and data; type 10 then Enter for design details (pin map, equations, schematic, firmware loop).
- Likely questions (see PROGRESS_PRESENTATION_GUIDE.pdf section 8): kappa = 0.15, RH clamp at 98 %, 25 kHz PWM, floating pin at 100 %, star ground, I2C vs analog sensors, HSPI vs VSPI, TFT lag fix, offline behaviour, BLE + SoftAP, AUTO/TURBO hysteresis, CADR test plan.
- Answer the question that was asked. If you do not know, say so, then explain how you would find out.""")


def main():
    fresh = not OUTPUT.exists()
    prs = Presentation(str(TEMPLATE if fresh else OUTPUT))
    if fresh:
        fill_title_from_template(prs)
        for i, s in enumerate(prs.slides):
            if slide_title_text(s) == "PRESENTER GUIDE":
                delete_slide(prs, i)
                break
        ids = prs.slides._sldIdLst
        design_id = ids[8]
        ids.remove(design_id)
        ids.append(design_id)
    closing(prs)
    build(prs, "problem", "bandara", problem)
    build(prs, "design", "nimsara", design)
    build(prs, "implementation", "weerasekara", implementation)
    build(prs, "results", "bopage", results)
    build(prs, "plan", "bopage", plan)
    build(prs, "summary", "bandara", summary)
    build(prs, "backup_results", None, backup_results, backup=True)
    build(prs, "backup_design", None, backup_design, backup=True)
    prs.save(str(OUTPUT))
    print(f"Saved {OUTPUT} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    main()
