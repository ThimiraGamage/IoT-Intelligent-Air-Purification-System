"""Fill the official BECS First Progress Report template.

Run from presentation/:  ../.venv-pres/bin/python report/build_report.py
"""
import copy
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "report" / "template" / "first_progress_report_template.docx"
OUTPUT = ROOT / "report" / "BECS_First_Progress_Report_Group.docx"
FIG = ROOT / "figures"
S = json.loads((ROOT / "data" / "summary.json").read_text())

RED = RGBColor(0xC0, 0x00, 0x00)
MAROON = "660000"
TABLE_PT = Pt(9)

TITLE = "Design and Development of an IoT-Based Intelligent Air Monitoring and Purification System"
MEMBERS = [
    ("EC/2022/021", "W. M. P. Weerasekara", "Hardware, airflow and UV-C lead"),
    ("EC/2022/016", "T. B. Bopage", "IoT, dashboard and experimental lead"),
    ("EC/2022/052", "H. G. T. Nimsara", "Calibration and machine-learning lead"),
    ("EC/2022/037", "K. G. H. D. Bandara", "System integration and evaluation lead"),
]

REFS = {
    "who": "World Health Organization, *WHO Global Air Quality Guidelines: Particulate Matter (PM2.5 and PM10), Ozone, "
           "Nitrogen Dioxide, Sulfur Dioxide and Carbon Monoxide*. Geneva, Switzerland: WHO, 2021.",
    "crilley": "L. R. Crilley *et al.*, "
               "“Evaluation of a low-cost optical particle counter (Alphasense OPC-N2) for ambient air monitoring,” "
               "*Atmos. Meas. Tech.*, vol. 11, no. 2, pp. 709–720, 2018, doi: 10.5194/amt-11-709-2018.",
    "diantonio": "A. Di Antonio, O. A. M. Popoola, B. Ouyang, J. Saffell and R. L. Jones, “Developing a relative humidity "
                 "correction for low-cost sensors measuring ambient particulate matter,” *Sensors*, vol. 18, no. 9, "
                 "Art. no. 2790, 2018, doi: 10.3390/s18092790.",
    "sht4x": "Sensirion AG, “SHT4x humidity and temperature sensor,” datasheet, sensirion.com.",
    "sps30": "Sensirion AG, “SPS30 particulate matter sensor,” datasheet, sensirion.com.",
    "sgp41": "Sensirion AG, “SGP41 VOC and NOx sensor,” datasheet, sensirion.com.",
    "intel": "Intel Corporation, “4-wire pulse width modulation (PWM) controlled fans specification,” Rev. 1.3, Sep. 2005.",
    "barkjohn": "K. K. Barkjohn, B. Gantt and A. L. Clements, “Development and application of a United States-wide "
                "correction for PM2.5 data collected with the PurpleAir sensor,” *Atmos. Meas. Tech.*, vol. 14, no. 6, "
                "pp. 4617–4637, 2021, doi: 10.5194/amt-14-4617-2021.",
    "petters": "M. D. Petters and S. M. Kreidenweis, “A single parameter representation of hygroscopic growth and cloud "
               "condensation nucleus activity,” *Atmos. Chem. Phys.*, vol. 7, no. 8, pp. 1961–1971, 2007, "
               "doi: 10.5194/acp-7-1961-2007.",
    "epa": "U.S. Environmental Protection Agency, “Technical assistance document for the reporting of daily air quality – "
           "the Air Quality Index (AQI),” EPA-454/B-24-002, May 2024.",
    "datactl": "[TO ADD: data-driven air-purifier control study cited in the concept note, IEEE format]",
    "uvgiopt": "[TO ADD: UVGI output-optimisation study cited in the concept note, IEEE format]",
    "kowalski": "W. Kowalski, *Ultraviolet Germicidal Irradiation Handbook: UVGI for Air and Surface Disinfection*. "
                "Berlin, Germany: Springer, 2009.",
    "breiman": "L. Breiman, “Random forests,” *Mach. Learn.*, vol. 45, no. 1, pp. 5–32, 2001.",
    "lstm": "S. Hochreiter and J. Schmidhuber, “Long short-term memory,” *Neural Comput.*, vol. 9, no. 8, "
            "pp. 1735–1780, 1997.",
    "aham": "Association of Home Appliance Manufacturers, “Method for measuring performance of portable household "
            "electric room air cleaners,” ANSI/AHAM AC-1-2020, 2020.",
}
ORDER = []


def cite(text):
    def sub(m):
        nums = []
        for key in m.group(1).split(","):
            key = key.strip().lstrip("@")
            if key not in ORDER:
                ORDER.append(key)
            nums.append(f"[{ORDER.index(key) + 1}]")
        return ", ".join(nums)
    return re.sub(r"\[(@[^\]]+)\]", sub, text)


TOKEN = re.compile(r"(\*\*.+?\*\*|\*.+?\*|\[TO ADD[^\]]*\])")


def add_runs(p, text, size=None, italic=None):
    for part in TOKEN.split(cite(text)):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); r.bold = True
        elif part.startswith("[TO ADD"):
            r = p.add_run(part); r.font.color.rgb = RED; r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        elif part.startswith("*") and len(part) > 2:
            r = p.add_run(part[1:-1]); r.italic = True
        else:
            r = p.add_run(part)
        if size:
            r.font.size = size
        if italic is not None and not part.startswith("*"):
            r.italic = italic


def set_text(p, text, size=None, italic=False):
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    for h in p._p.findall(qn("w:hyperlink")):
        p._p.remove(h)
    add_runs(p, text, size=size, italic=italic)
    return p


def insert_after(p, text, style=None, italic=False, size=None):
    new = OxmlElement("w:p")
    p._p.addnext(new)
    np_ = Paragraph(new, p._parent)
    np_.style = style or p.style
    add_runs(np_, text, size=size, italic=italic)
    return np_


def write(p, paras):
    set_text(p, paras[0])
    for t in paras[1:]:
        p = insert_after(p, t)
    return p


def delete(el):
    el.getparent().remove(el)


def paragraphs_after(doc, heading_text):
    body = doc.element.body
    found = False
    for el in body.iterchildren():
        if el.tag == qn("w:p"):
            p = Paragraph(el, doc)
            if found:
                yield p
            elif p.text.strip() == heading_text:
                found = True


def find_after(doc, heading_text, startswith):
    for p in paragraphs_after(doc, heading_text):
        if p.text.strip().startswith(startswith):
            return p
    raise KeyError(f"{startswith!r} after {heading_text!r}")


def caption_before(tbl, text):
    new = OxmlElement("w:p")
    tbl._tbl.addprevious(new)
    p = Paragraph(new, tbl._parent)
    add_runs(p, text, size=Pt(9.5), italic=True)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    return p


def set_cell(cell, text, bold=False):
    for extra in cell.paragraphs[1:]:
        delete(extra._p)
    p = cell.paragraphs[0]
    set_text(p, text, size=TABLE_PT)
    if bold:
        for r in p.runs:
            r.bold = True
    p.paragraph_format.space_after = Pt(0)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def fill_table(tbl, rows, header=None):
    if header:
        for c, h in zip(tbl.rows[0].cells, header):
            set_cell(c, h, bold=True)
    else:
        for c in tbl.rows[0].cells:
            for p in c.paragraphs:
                for r in p.runs:
                    r.font.size = TABLE_PT
    template_row = tbl.rows[-1]._tr
    while len(tbl.rows) - 1 < len(rows):
        tbl._tbl.append(copy.deepcopy(template_row))
    while len(tbl.rows) - 1 > len(rows):
        delete(tbl.rows[-1]._tr)
    for row, values in zip(tbl.rows[1:], rows):
        for c, v in zip(row.cells, values):
            set_cell(c, v)


def set_widths(tbl, widths_cm):
    tblPr = tbl._tbl.tblPr
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout"); tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is not None:
        tblW.set(qn("w:type"), "dxa"); tblW.set(qn("w:w"), str(int(sum(widths_cm) * 567)))
    grid = tbl._tbl.tblGrid
    for gc in list(grid):
        grid.remove(gc)
    for w in widths_cm:
        gc = OxmlElement("w:gridCol"); gc.set(qn("w:w"), str(int(w * 567))); grid.append(gc)
    for row in tbl.rows:
        for c, w in zip(row.cells, widths_cm):
            c.width = Cm(w)


OMML_NS = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def mr(text, upright=False):
    """Math run. Plain (upright) text for functions, units and multi-letter names."""
    sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if upright else ""
    return f'<m:r>{sty}<m:t xml:space="preserve">{_esc(text)}</m:t></m:r>'


def sub_(base, subscript):
    return f"<m:sSub><m:e>{base}</m:e><m:sub>{subscript}</m:sub></m:sSub>"


def frac(num, den):
    return f"<m:f><m:num>{num}</m:num><m:den>{den}</m:den></m:f>"


def paren(inner):
    return f"<m:d><m:e>{inner}</m:e></m:d>"


def equation(after, omml_inner, number):
    """Insert a real Word (OMML) equation after a paragraph, with an optional (n) label on the right."""
    from docx.enum.text import WD_TAB_ALIGNMENT
    p = insert_after(after, "", style=after.style)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.0
    math = parse_xml(f"<m:oMath {OMML_NS}>{omml_inner}</m:oMath>")
    if number is None:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p._p.append(math)
        return p
    ts = p.paragraph_format.tab_stops
    ts.add_tab_stop(Cm(8), WD_TAB_ALIGNMENT.CENTER)
    ts.add_tab_stop(Cm(16), WD_TAB_ALIGNMENT.RIGHT)
    p.add_run().add_tab()
    p._p.append(math)
    p.add_run().add_tab()
    p.add_run(f"({number})")
    return p


def picture_paragraph(p, path, width_cm):
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(0)


def figure_caption(p, text):
    set_text(p, text, size=Pt(9.5), italic=True)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(6)


def main():
    doc = Document(str(TEMPLATE))
    body = doc.element.body
    T = list(doc.tables)

    # Instructions section, cover heading and placeholder note go.
    for el in list(body.iterchildren()):
        if el.tag == qn("w:p") and Paragraph(el, doc).text.strip() == "[Cover page]":
            delete(el)
            break
        if el.tag in (qn("w:p"), qn("w:tbl")):
            delete(el)
    for p in doc.paragraphs:
        if p.text.strip() == "[Add or delete rows to match your team.]":
            delete(p._p)
        elif p.text.strip() == "[Declaration and supervisor endorsement]":
            set_text(p, "Declaration and Supervisor Endorsement")

    normal = doc.styles["Normal"].paragraph_format
    normal.space_after, normal.line_spacing = Pt(5), 1.15
    for name, before, after in (("Heading 2", 10, 3), ("Heading 3", 6, 2)):
        pf = doc.styles[name].paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
    for sec in doc.sections:
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2.5)

    # ---------------- Cover page ----------------
    fill_table(T[2], [
        ["Project title", TITLE],
        ["Team number", "[TO ADD: team no.]"],
        ["Principal Supervisor", "Dr. W G C Kumarage, Department of Physics and Electronics"],
        ["Co-supervisor(s)", "Dr. J A Seneviratne; Dr. P L A K Piyumal [TO ADD: departments]"],
        ["Date of submission", "[TO ADD: DD] / 12 / 2026"],
    ])
    fill_table(T[3], [list(m) for m in MEMBERS])
    decl = next(p for p in doc.paragraphs if p.text.startswith("Declaration by the team."))
    set_text(decl, "**Declaration by the team.** We declare that this report is our own work, except where the work of "
             "others is acknowledged by citation. Data, figures, code and ideas from other sources are cited in the text "
             "and listed in the references. Use of AI-assisted tools: AI coding assistants (Cursor and Google Antigravity) "
             "were used to draft firmware and web-application code, to generate figures from the logged data and to draft "
             "parts of this report. Every use is recorded in AI_ACTIVITY_LOG.md in the project repository, and the output "
             "was checked by compiling and testing on the hardware, by 58 automated web-application tests, by recomputing "
             "results from the raw Firebase data, and by team review.")
    fill_table(T[4], [[m[0], m[1], "", ""] for m in MEMBERS])
    fill_table(T[5], [["Dr. W G C Kumarage", "", ""]])
    for tbl in (T[4], T[5]):
        for row in tbl.rows[1:]:
            row.height = Cm(0.9)

    # ---------------- Abstract ----------------
    abstract_h = next(p for p in doc.paragraphs if p.text.strip() == "Abstract")
    abstract_h.paragraph_format.page_break_before = True
    gf = S["pm25_raw"]["mean"] / S["pm25_corrected"]["mean"]
    write(find_after(doc, "Abstract", "[Abstract text]"), [
        "Low-cost air purifiers switch a few fixed fan speeds on raw optical-sensor readings, yet optical PM2.5 sensors "
        "over-read strongly in humid air. This project is developing OxyNest, an ESP32-based IoT air monitoring and purification system that "
        "combines humidity-corrected multi-pollutant sensing, continuous dual-fan control, short-term forecasting and "
        "airflow-aware UV-C dose control. In Semester 1 the Sensirion sensing node, κ-Köhler humidity correction, EPA 2024 "
        "AQI, TFT interface, dual 25 kHz PWM fans with continuous AUTO control, microSD logging and a Firebase web "
        "application were implemented. "
        f"In an {S['span_h']:.1f} h overnight run at a mean relative humidity of {S['rh']['mean']:.1f} %, the correction "
        f"reduced the mean PM2.5 from {S['pm25_raw']['mean']:.1f} to {S['pm25_corrected']['mean']:.1f} µg/m³ "
        f"(−{S['pm25_reduction_pct']:.0f} %), and the fan duty followed the control law in {S['auto_agree_pct']:.0f} % of "
        f"{S['auto_checked']} samples. Cloud control latency was about 1.5 s and all 58 web-application tests passed. "
        "Semester 2 will build the filtered, interlocked UV-C purifier, calibrate the node against a reference instrument, "
        "train Random Forest and LSTM models, and compare predictive control with threshold control.",
    ])
    set_text(find_after(doc, "Abstract", "Keywords:"),
             "**Keywords:** indoor air quality; low-cost sensors; humidity correction; ESP32; Internet of Things; predictive control")

    # ---------------- 1 Introduction ----------------
    write(find_after(doc, "1.1 Background and problem statement", "[Write here]"), [
        "People spend most of their time indoors, where fine particulate matter (PM2.5) from cooking, combustion and "
        "outdoor infiltration, and volatile organic compounds (VOCs) from cleaning products and furnishings, harm health. "
        "The World Health Organization (WHO) 2021 guidelines lowered the PM2.5 guideline values to 5 µg/m³ as an annual "
        "mean and 15 µg/m³ as a 24-hour mean [@who]. In a humid tropical climate such as Sri Lanka's, however, indoor relative humidity (RH) is often "
        "above 80 %, and low-cost optical PM sensors over-read because hygroscopic particles absorb water and grow "
        "[@crilley, @diantonio].",
        "**Problem statement.** Affordable purifiers act on uncorrected optical readings, ignore gaseous pollutants, switch "
        "between a few fixed fan speeds only after a threshold is crossed, and depend on vendor apps without offline "
        "logging, so users in humid homes get misleading readings and a purifier that runs more or less than needed.",
    ])
    set_text(find_after(doc, "1.2 Aim, objectives and specifications", "Aim:"),
             "**Aim:** To design, build and evaluate a low-cost IoT air monitoring and purification system that uses "
             "humidity-corrected multi-pollutant sensing and short-term prediction to coordinate fan speed and UV-C operation.")
    caption_before(T[6], "Table 1.1 – Objectives, measurable specifications and status")
    fill_table(T[6], [
        ["O1", "Build and calibrate an ESP32 sensing node for PM, VOC, NOx, temperature and RH",
         "PM1/2.5/4/10 every 5 s; T ±0.2 °C, RH ±1.8 % [@sht4x]; RH correction up to 98 % RH; after calibration "
         "R² ≥ 0.80 and RMSE ≤ 5 µg/m³ (1-h PM2.5) against a reference", "T1",
         "In progress: node done; calibration Sem. 2"],
        ["O2", "Develop and compare Random Forest and LSTM short-term forecasts",
         "15-min-ahead PM2.5 forecast with lower MAE than a persistence baseline; RF and LSTM compared by MAE, RMSE, R²",
         "T2", f"In progress: {S['all_devices_records']:,} records"],
        ["O3", "Construct a purifier with HEPA filter, activated carbon and a sealed, interlocked UV-C stage",
         "Clean-air delivery rate (CADR) ≥ 120 m³/h (4 air changes per hour in a 30 m³ room); UV-C off ≤ 100 ms after "
         "the enclosure opens", "T3", "Not started: driver schematic done"],
        ["O4", "Implement coordinated fan and UV-C control",
         "Continuous 0–100 % dual-fan duty at 25 kHz; 0–100 % ramp ≤ 2 s; cloud command latency ≤ 2 s; estimated UV-C "
         "dose within ±10 % of target at all fan speeds", "T4",
         "In progress: fans done; UV-C Sem. 2"],
        ["O5", "Provide real-time visualisation and compare adaptive with threshold control",
         "Live dashboard (5 s update) on Android, PC and iPhone; offline microSD log; lower energy (Wh) at equal or "
         "lower mean PM2.5 than threshold control", "T5",
         "In progress: dashboard done; comparison Sem. 2"],
    ])
    write(find_after(doc, "1.3 Scope and changes since the proposal", "[Write here]"), [
        "**Scope.** One room-scale prototype, bench and chamber tests, and indoor/outdoor monitoring; UV-C is reported "
        "as delivered dose, not pathogen inactivation. Constraints: the LKR 215,000 budget and access to a reference "
        "instrument and test chamber.",
        "**Changes since the proposal.** (i) PMS7003 → Sensirion SPS30 (four mass bins, self-cleaning) [@sps30]. "
        "(ii) SCD41 and BME680/SGP30 → SHT41 and SGP41 on one I²C bus [@sht4x, @sgp41]; CO₂, an occupancy indicator "
        "rather than a purification target, is no longer measured. (iii) One fan → two 4-wire PWM fans with continuous "
        "control [@intel]. The objectives are unchanged.",
    ])

    # ---------------- 2 Literature ----------------
    set_text(find_after(doc, "2.1 Review of existing work", "Search approach."),
             "**Search approach.** IEEE Xplore, ScienceDirect, MDPI and Google Scholar (2015–2026): “low-cost PM sensor "
             "humidity correction”, “κ-Köhler”, “air purifier control”, “air quality forecasting LSTM”, “UVGI dose”; "
             "plus standards and datasheets.")
    set_text(find_after(doc, "2.1 Review of existing work", "[Theme 1]."),
             "**Low-cost particulate sensing and humidity correction.** Optical sensors size particles by light "
             "scattering, so water uptake at high RH inflates the reported mass. Crilley et al. [@crilley] co-located an "
             "Alphasense OPC-N2 with reference instruments and found large positive errors at RH above about 85 %, which "
             "they reduced with a correction based on κ-Köhler theory [@petters]. Di Antonio et al. [@diantonio] "
             "developed a size-resolved κ-Köhler correction and showed that a single hygroscopicity parameter κ captures "
             "the RH dependence. Barkjohn et al. [@barkjohn] instead fitted an empirical linear correction "
             "(PM2.5 = 0.524·PA − 0.0862·RH + 5.75) to PurpleAir sensors across the USA. Empirical fits are simple but "
             "site-specific, whereas κ-Köhler corrections are physically based but need κ, which depends on aerosol "
             "composition. Tropical indoor data at RH above 80 % are scarce.")
    set_text(find_after(doc, "2.1 Review of existing work", "[Theme 2]."),
             "**Gas sensing and air-quality indices.** Metal-oxide sensors such as the MQ-135 are cheap but drift and "
             "respond to many gases through an analog output, whereas the Sensirion SGP41 provides digital VOC and NOx "
             "indices with on-chip humidity compensation [@sgp41]. The US EPA revised the AQI in 2024 and lowered the "
             "PM2.5 “Good” breakpoint to 9.0 µg/m³ [@epa].")
    set_text(find_after(doc, "2.1 Review of existing work", "[Theme 3]."),
             "**Purifier control, prediction and UV-C.** Commercial purifiers use threshold-triggered stepped fan "
             "control. Data-driven control has been reported to maintain indoor PM2.5 with lower energy "
             "use [@datactl], and UVGI studies have optimised lamp output for changing operating conditions [@uvgiopt]. "
             "UV-C dose is the product of irradiance and exposure time, so faster airflow shortens the residence time in "
             "the irradiated zone and lowers the delivered dose [@kowalski]. Random Forest [@breiman] and LSTM [@lstm] "
             "models are widely used for short-term air-quality forecasting, but they are rarely coupled to the actuator "
             "that changes the air they predict.")
    caption_before(T[7], "Table 2.1 – Comparison of existing solutions")
    fill_table(T[7], [
        ["[@crilley]", "OPC-N2 optical counter co-located with reference; κ-Köhler correction",
         "Positive error above ~85 % RH; corrected PM agreed better with reference", "Physically based; reference-validated",
         "Outdoor, temperate site; κ fitted per site"],
        ["[@diantonio]", "Size-resolved κ-Köhler RH correction", "One κ captured the RH dependence",
         "Few parameters; transferable formula", "Needs size bins; κ depends on aerosol composition"],
        ["[@barkjohn]", "Empirical US-wide linear correction for PurpleAir", "PM2.5 = 0.524·PA − 0.0862·RH + 5.75",
         "Simple; large national dataset", "Sensor- and site-specific; outdoor only"],
    ])
    write(find_after(doc, "2.3 Research gap and justification of the approach", "[Write here]"), [
        "**Gap.** No low-cost platform has been reported that combines RH-corrected multi-pollutant sensing, continuous "
        "fan control, short-term prediction and airflow-aware UV-C dose control, and evaluates them together against "
        "threshold control under humid tropical indoor conditions.",
        "**Justification.** The κ-Köhler correction [@diantonio, @petters] was chosen over an empirical fit [@barkjohn] "
        "because no co-located reference data were available in Semester 1 and it needs only one parameter; κ = 0.15, a "
        "moderate value for organic-rich indoor aerosol, will be fitted once reference data are collected. The review set the RH clamp, the AQI version and the calibration metrics "
        "(R², RMSE) used in Table 1.1.",
    ])

    # ---------------- 3 Design ----------------
    arch_caption = find_after(doc, "3.1 System architecture", "Figure 3.1")
    arch_slot = find_after(doc, "3.1 System architecture", "[Insert block diagram here]")
    intro = find_after(doc, "3.1 System architecture", "Show the whole system")
    insert_after(intro, "Figure 3.1 shows the system. Three Sensirion sensors share one 100 kHz I²C bus. The ESP32 "
        "corrects and converts the readings, runs the AUTO law, drives the TFT (HSPI), logs to microSD (VSPI) and drives "
        "two 25 kHz PWM fans with tachometer feedback; UV-C and its interlock follow in Semester 2. Firebase receives live "
        "data every 5 s and history every 60 s, and the ESP32 polls for commands every 1.5 s over a persistent TLS link. "
        "A 15 V input with battery backup feeds the 12 V and logic rails (Figure 3.2).", style=doc.styles["Normal"])
    picture_paragraph(arch_caption, FIG / "block_diagram.png", 11.0)
    figure_caption(arch_slot, "Figure 3.1 – Block diagram of the OxyNest system (signal, data and power flows)")
    caption_before(T[8], "Table 3.1 – Key design decisions")
    fill_table(T[8], [
        ["Microcontroller", "ESP32, ESP8266, STM32 + Wi-Fi module", "Wi-Fi and BLE on chip, two SPI buses, hardware PWM, cost",
         "ESP32: Wi-Fi and BLE on one chip, 25 kHz LEDC PWM, dual core"],
        ["PM sensor", "PMS7003, PMS5003, Sharp GP2Y, SPS30", "Size bins, lifetime, fouling resistance, interface",
         "SPS30: four mass bins, typical size, auto-clean, I²C [@sps30]"],
        ["Gas, T and RH sensors", "MQ-135, BME680, SGP30, SGP41 + SHT41", "Digital output, drift, compensation",
         "SGP41 + SHT41: VOC/NOx indices compensated with SHT41 T/RH [@sgp41, @sht4x]"],
        ["Fan drive", "DC voltage control, 3-pin fan, 4-wire PWM", "Speed range, noise, speed feedback",
         "4-wire PWM at 25 kHz: inaudible, full range, RPM feedback [@intel]"],
    ])
    s1 = find_after(doc, "3.3 Detailed design and verification", "[Sub-system 1].")
    set_text(s1, "**Sensing and data processing.** The RH correction uses the κ-Köhler growth factor GF [@diantonio, @petters]:")
    eq1 = equation(s1, "".join([
        mr("GF = 1 + κ·"), frac(sub_(mr("a"), mr("w", True)), mr("1 − ") + sub_(mr("a"), mr("w", True))),
        mr(",    "), sub_(mr("a"), mr("w", True)), mr(" = "), mr("min", True),
        paren(mr("RH, 98 %", True)), mr(" / 100,    "),
        sub_(mr("PM", True), mr("corr", True)), mr(" = "),
        frac(sub_(mr("PM", True), mr("raw", True)), mr("GF")),
    ]), 1)
    t1 = insert_after(eq1, "with κ = 0.15. Clamping a_w at 0.98 avoids the singularity at saturation. The AQI follows "
        "the US EPA piecewise-linear formula [@epa]:")
    eq2 = equation(t1, "".join([
        mr("I = "), frac(sub_(mr("I"), mr("hi", True)) + mr(" − ") + sub_(mr("I"), mr("lo", True)),
                         sub_(mr("BP", True), mr("hi", True)) + mr(" − ") + sub_(mr("BP", True), mr("lo", True))),
        mr("·"), paren(mr("C − ") + sub_(mr("BP", True), mr("lo", True))), mr(" + "), sub_(mr("I"), mr("lo", True)),
    ]), 2)
    t1b = insert_after(eq2, "where C is the PM2.5 concentration and BP and I are the breakpoint concentrations and "
        "index values that bound C. At RH = 80 %, GF = 1.60, so a raw 32.0 µg/m³ becomes 20.0 µg/m³, which is AQI 71 "
        "(Moderate) by the 2024 breakpoints. The ESP32 output matched this hand calculation, and the logged growth "
        "factors follow Eq. (1) exactly.")
    s2 = find_after(doc, "3.3 Detailed design and verification", "[Sub-system 2].")
    s2.paragraph_format.keep_with_next = True
    set_text(s2, "**Fan control.** In AUTO mode the duty is the larger of a PM term and a VOC term, limited to 25–100 %:")
    # move the fan paragraph below the AQI explanation
    t1b._p.addnext(s2._p)
    pm_term = "".join([
        sub_(mr("D"), mr("PM", True)), mr(" = 25 + 75·"), mr("min", True),
        paren(mr("1, ") + frac(mr("PM2.5 − 5", True), mr("50", True))), mr(" %", True),
    ])
    voc_term = "".join([
        sub_(mr("D"), mr("VOC", True)), mr(" = 25 + 75·"), mr("min", True),
        paren(mr("1, ") + frac(mr("VOC − 100", True), mr("180", True))), mr(" %", True),
    ])
    eq3a = equation(s2, pm_term + mr(",      ") + voc_term, None)
    eq3a.paragraph_format.space_after = Pt(0)
    eq3 = equation(eq3a, "".join([
        mr("D = "), mr("max", True),
        paren(sub_(mr("D"), mr("PM", True)) + mr(", ") + sub_(mr("D"), mr("VOC", True))),
    ]), 3)
    t2 = insert_after(eq3, "The fans therefore idle quietly in clean air and reach full speed at 55 µg/m³ or a VOC index "
        "of 280. A slew limit of 2 % per 40 ms gives a full 0–100 % ramp in 2 s without current surges. The 25 kHz PWM "
        "follows the Intel 4-wire specification [@intel]; at 100 % the PWM pin is released so the fan's own pull-up gives "
        "full speed. Speed is measured as RPM = 30 000·N/Δt_ms (two tachometer pulses per revolution).")
    t3 = insert_after(t2, "**Power hardware.** The main board (Figure 3.2) has a 15 V input with IRF4905 battery "
        "switch-over, LM7812/LM317 regulators, IRLZ44N drivers for the fans and UV-C, and an ADS1115 ADC.")
    fig32 = insert_after(t3, "")
    picture_paragraph(fig32, ROOT / "assets" / "schematic.jpg", 7.0)
    figure_caption(insert_after(fig32, ""), "Figure 3.2 – Main-board schematic (Sensor v1.0, EasyEDA)")

    # ---------------- 4 Implementation ----------------
    caption_before(T[9], "Table 4.1 – Progress against the Semester 1 plan")
    fill_table(T[9], [
        ["Sensing node; RH correction, AQI, TVOC", "Integrate sensors; verify equations", "Completed", "100 %", "Fig. 5.1, Sec. 3.3"],
        ["TFT interface", "Live local display", "Completed", "100 %", "Fig. 4.1(b)"],
        ["Dual-fan PWM control", "Continuous AUTO with RPM feedback", "Completed", "100 %", "Table 5.1"],
        ["microSD log; BLE + SoftAP set-up", "Offline operation and Wi-Fi set-up", "Completed", "100 %", "Sec. 4.2"],
        ["Firebase and web application", "Dashboard, control, sharing", "Completed", "100 %", "Fig. 4.1(c)"],
        ["Main-board schematic and PCB", "Schematic and PCB layout", "In progress", "[TO ADD] %", "Fig. 3.2"],
        ["Reference co-location and dataset", "Start co-location and data collection", "In progress", "[TO ADD] %",
         f"{S['all_devices_records']:,} records"],
        ["Airflow/UV-C characterisation; RF baseline", "Characterise outputs; baseline model", "Not started", "0 %", "–"],
    ])
    built = write(find_after(doc, "4.2 What has been built so far", "[Write here]"), [
        "The firmware reads the sensors every 5 s (SGP41 every 1 s), applies Eqs. (1)–(3), redraws only changed regions "
        "of the 2.8-inch TFT, logs CSV rows to microSD and publishes to Firebase, using 62 % of flash and 21 % of RAM. "
        "The React/TypeScript web application shows live and historical data, sends seven controls and supports "
        f"sharing; 58 of 58 tests pass. Three nodes have logged {S['all_devices_records']:,} records since 29 November.",
        "**Problems solved.** (i) Firebase HTTPS uploads failed with “connection refused” because Bluetooth and the TLS "
        "handshake did not fit together in the ESP32 heap; BLE and SoftAP now shut down once Wi-Fi connects, and holding "
        "BOOT for 3 s re-enters set-up. (ii) The 3.3 V PWM signal capped fan speed at 100 % duty; the pin is now "
        "released at 100 %. (iii) A schematic review found that the fan and UV-C gate drives use "
        "GPIO 19 and 13, which the firmware uses for the microSD and TFT buses; this will be corrected before PCB layout.",
    ])
    cap41 = find_after(doc, "4.2 What has been built so far", "Figure 4.1")
    slot41 = find_after(doc, "4.2 What has been built so far", "[Insert figure here]")
    ph = doc.add_table(rows=1, cols=3)
    ph.style = T[9].style
    for c, label in zip(ph.rows[0].cells, ["(a) assembled sensor node and fans", "(b) 2.8-inch TFT running",
                                            "(c) OxyNest web app with live data"]):
        set_cell(c, f"[TO ADD: photo – {label}]")
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    ph.rows[0].height = Cm(2.2)
    cap41._p.addprevious(ph._tbl)
    delete(slot41._p)
    figure_caption(cap41, "Figure 4.1 – Prototype evidence: (a) sensor node, (b) TFT interface, (c) web application")
    write(find_after(doc, "4.3 Proof-of-concept demonstration", "[Write here]"), [
        "Changing the fan speed in the web application changes both fans within about 1.5 s while the TFT shows "
        "corrected PM2.5, AQI and TVOC live; a 30-second video of this loop will be shown at the presentation.",
    ])

    # ---------------- 5 Testing ----------------
    caption_before(T[10], "Table 5.1 – Test plan and results so far")
    c = S["continuous_agree_pct"] * S["continuous_checked"] / 100
    fill_table(T[10], [
        ["T1", "O1", "Overnight indoor log; Semester 2 co-location with a reference monitor (1-h means)", "R² ≥ 0.80, RMSE ≤ 5 µg/m³ against reference; cf. [@barkjohn]",
         f"Measured: 9 channels live; GF {S['gf']['mean']:.2f} at {S['rh']['mean']:.0f} % RH; "
         f"{S['pm25_raw']['mean']:.1f} → {S['pm25_corrected']['mean']:.1f} µg/m³; no reference yet", "Semester 1 / 2"],
        ["T2", "O2", "Chronological 70/15/15 split of logged data; RF and LSTM",
         "15-min MAE below persistence baseline; compare RMSE and R²",
         f"Dataset of {S['all_devices_records']:,} records from 3 nodes; models not trained", "Semester 2"],
        ["T3", "O3", "Chamber decay test, ANSI/AHAM AC-1 [@aham]; interlock timing",
         "CADR ≥ 120 m³/h; UV-C off ≤ 100 ms", "Not started", "Semester 2"],
        ["T4", "O4", "Logged duty vs Eq. (3); app-to-fan timing; UV radiometer",
         "Duty agrees within ±2 %; ramp ≤ 2 s; latency ≤ 2 s; dose within ±10 %",
         f"Measured: staged law {S['auto_agree_pct']:.0f} % of {S['auto_checked']}; continuous law {c:.0f}/"
         f"{S['continuous_checked']} within ±2 %; latency ≈ 1.5 s; max {S['fan_rpm_max']:,.0f} rpm", "Semester 1 / 2"],
        ["T5", "O5", "Dashboard on 3 platforms; Vitest; energy meter, adaptive vs threshold",
         "All controls work; tests pass; lower Wh at equal mean PM2.5",
         "Measured: 58/58 tests; works on 3 platforms; comparison not started", "Semester 1 / 2"],
    ])
    slot = find_after(doc, "5.2 Analysis and discussion", "[Insert graph or table here]")
    picture_paragraph(slot, FIG / "results_pm25.png", 9.0)
    fig51 = insert_after(slot, "")
    figure_caption(fig51, "Figure 5.1 – Raw and RH-corrected PM2.5 with relative humidity, overnight run, 18–19 Dec 2026")
    expected = round(S["span_h"] * 60) + 1
    write(find_after(doc, "5.2 Analysis and discussion", "[Write the analysis here]"), [
        f"**Set-up.** One node logged once per minute in a closed indoor room from {S['start'][11:]} on 18 Dec to "
        f"{S['end'][11:]} on 19 Dec 2026 ({S['span_h']:.1f} h). The SPS30 precision is ±10 µg/m³ below 100 µg/m³ "
        f"[@sps30] and the SHT41 accuracy is ±0.2 °C and ±1.8 % RH [@sht4x]. Of {expected} expected samples, "
        f"{S['timestamped']} arrived ({S['completeness_pct']:.1f} %); gaps were Wi-Fi drop-outs.",
        f"**Results.** RH stayed between {S['rh']['min']:.1f} and {S['rh']['max']:.1f} % (mean {S['rh']['mean']:.1f} ± "
        f"{S['rh']['sd']:.1f} %), so the mean growth factor was {S['gf']['mean']:.2f} ± {S['gf']['sd']:.2f}, and the "
        f"corrected PM2.5 was {S['pm25_corrected']['mean']:.1f} ± {S['pm25_corrected']['sd']:.1f} µg/m³ against "
        f"{S['pm25_raw']['mean']:.1f} ± {S['pm25_raw']['sd']:.1f} µg/m³ raw, a {S['pm25_reduction_pct']:.0f} % reduction "
        f"(Figure 5.1). The raw median of {S['pm25_raw']['median']:.1f} µg/m³ is “Unhealthy for Sensitive Groups” by the "
        f"2024 AQI, whereas the corrected median of {S['pm25_corrected']['median']:.1f} µg/m³ is “Moderate” [@epa]: "
        "humidity alone changes the reported category, which motivates O1. The AUTO controller agreed with its rule in all "
        f"{S['auto_checked']} samples under the staged firmware, and in {c:.0f} of {S['continuous_checked']} samples "
        f"(mean absolute error {S['continuous_mean_abs_err']:.1f} %) after the continuous firmware was installed at "
        f"{S['continuous_switch'][11:]}; the differences are most likely samples logged while the duty was still ramping. "
        "**Limitation:** without a reference instrument the correction is verified only against its model; κ will be "
        "fitted in Semester 2.",
    ])

    # ---------------- 6 Management ----------------
    write(find_after(doc, "6.1 Semester 1 review and Semester 2 plan", "[Write here]"), [
        "**Semester 1 review.** Electronics, firmware and web application were completed; the enclosure, reference "
        "co-location, airflow/UV-C characterisation and RF baseline slipped to Semester 2 because of the BLE/TLS memory "
        "problem and the sensor change. Table 6.1 gives the plan; M1–M5 are [TO ADD: actual months].",
    ])
    caption_before(T[11], "Table 6.1 – Semester 2 plan (shaded cells: task active; M-1 to M-4: milestones)")
    plan = [
        ("HEPA + carbon enclosure and airflow ducting", "Weerasekara", {1, 2}, "M-1: enclosure built"),
        ("UV-C stage, interlock, MOSFET power stage, PCB", "Weerasekara", {1, 2}, "Safe UV-C stage"),
        ("Reference co-location and κ fitting (R², RMSE)", "Nimsara", {1, 2, 3}, "M-2: calibrated data"),
        ("Data cleaning, Random Forest → LSTM", "Nimsara", {2, 3, 4}, "Trained models"),
        ("Chamber CADR, noise and power tests", "Bopage", {3, 4}, "M-3: CADR results"),
        ("Predictive fan + UV-C control vs AUTO", "Bandara", {3, 4}, "Comparison results"),
        ("Statistics, dissertation and viva", "All", {4, 5}, "M-4: dissertation"),
    ]
    fill_table(T[11], [[t, who, "", "", "", "", "", m] for t, who, _, m in plan])
    for row, (_, _, months, _) in zip(T[11].rows[1:], plan):
        for m in range(1, 6):
            if m in months:
                shade(row.cells[1 + m], MAROON)
    write(find_after(doc, "6.2 Team organisation and logbook", "[Write here]"), [
        "The team meets [TO ADD: weekly?] and uses a shared GitHub repository (feature branches, AI activity log), a "
        "shared OneDrive folder and a group chat.",
    ])
    set_text(find_after(doc, "6.2 Team organisation and logbook", "Supervisor meetings held"),
             "**Supervisor meetings held:** [TO ADD] · **Logbook last updated on:** [TO ADD]")
    caption_before(T[12], "Table 6.2 – Risk register")
    fill_table(T[12], [
        ["No reference PM instrument available", "M", "H",
         "Borrow a department monitor; else co-locate with a public reference station",
         "Nimsara"],
        ["Too little clean data for LSTM", "M", "M", "Log continuously on 3 nodes; microSD backup; outlier filter; "
         "Random Forest fallback", "Nimsara"],
        ["UV-C exposure or electrical fault", "L", "H", "Sealed chamber with reed-switch interlock; fused 12 V rail; star "
         "ground", "Weerasekara"],
        ["Delivery delay (HEPA, UV-C lamp)", "M", "M", "Order in M1; local alternatives identified", "Bandara"],
    ])
    set_text(find_after(doc, "6.3 Risks, resources and budget", "Budget:"),
             "**Budget:** allocated LKR 215,000 (LKR 130,000 in Semester 1 and LKR 85,000 in Semester 2) · spent LKR "
             "[TO ADD] · remaining LKR [TO ADD]. **Still needed:** HEPA and activated-carbon filters, UV-C source and "
             "driver, enclosure materials, reed switch, and access to a reference PM monitor and a test chamber.")
    caption_before(T[13], "Table 6.3 – Ethical, professional and safety considerations")
    fill_table(T[13], [
        ["Electrical and laboratory safety (mains, batteries, soldering, chemicals)",
         "15 V adapter input, no mains on the board; fused rails; supervised battery charging; fume extraction when "
         "soldering. UV-C runs only inside a sealed, interlocked enclosure; UV-blocking eyewear during characterisation."],
        ["Human participants, personal or health data (consent, privacy, ethical clearance)",
         "No human participants; only environmental readings from the team's own rooms. Firebase Authentication limits "
         "each device to its owner and invited users; Wi-Fi passwords stay on the ESP32. The dashboard is labelled "
         "indicative, not a certified health monitor."],
        ["Environmental impact and disposal",
         "UV-C LEDs preferred to avoid mercury; filters, lamps and electronics go through the department e-waste route."],
        ["Standards, regulations, software licences and intellectual property",
         "Follows WHO [@who], US EPA AQI [@epa], ANSI/AHAM AC-1 [@aham] and the Intel fan specification [@intel]; "
         "open-source libraries used under their licences."],
        ["Academic integrity and acknowledgement of others' work",
         "All sources cited; AI-assisted tools declared, logged and checked (see Declaration)."],
    ])

    # ---------------- 7 Conclusions ----------------
    write(find_after(doc, "7. Conclusions and Next Steps", "[Write here]"), [
        "All Semester 1 electronics, firmware and cloud sub-systems work as a proof of concept (O1 except calibration, "
        f"and the fan and dashboard parts of O4 and O5). At {S['rh']['mean']:.0f} % RH, raw PM2.5 read {gf:.1f}× the "
        "corrected value, enough to change the AQI category, and the fan controller followed its law in "
        f"{S['auto_agree_pct']:.0f} % of {S['auto_checked']} samples. Semester 2 will build the interlocked UV-C purifier, "
        "calibrate the node, train the forecasts and test whether predictive control saves energy at equal air quality.",
    ])

    # ---------------- Appendix A ----------------
    caption_before(T[14], "Table A.1 – Individual contribution statements [TO ADD: each member to confirm, edit and sign]")
    fill_table(T[14], [
        ["EC/2022/021, W. M. P. Weerasekara",
         "Designed the main-board schematic and started the PCB layout; wired the dual fans and "
         "tachometers; leads the enclosure, airflow and UV-C interlock work.", "Fig. 3.2; PCB/Air_Purifier; logbook", ""],
        ["EC/2022/016, T. B. Bopage",
         "Built the OxyNest web application (authentication, live charts, seven controls, "
         "sharing); set up Firebase database and hosting; ran the web tests.",
         "web-dashboard/; Fig. 4.1(c)", ""],
        ["EC/2022/052, H. G. T. Nimsara",
         "Implemented and checked the κ-Köhler, AQI and TVOC conversions; planned reference "
         "co-location and the RF/LSTM pipeline.",
         "ESP32 firmware; Eqs. (1)–(2)", ""],
        ["EC/2022/037, K. G. H. D. Bandara",
         "Integrated the sensing, display and cloud firmware; analysed the overnight dataset; "
         "prepared the presentation and report.",
         "Fig. 5.1; Table 5.1", ""],
    ])

    # ---------------- References ----------------
    ref_h = next(p for p in doc.paragraphs if p.text.strip() == "References")
    old = [p for p in paragraphs_after(doc, "References")]
    examples = []
    for p in old:
        if p.style.name.startswith("Heading"):
            break
        examples.append(p)
    anchor = examples[-1]
    for i, key in enumerate(ORDER, 1):
        anchor = insert_after(anchor, f"[{i}] " + REFS[key], style=doc.styles["Normal"], size=Pt(9))
        anchor.paragraph_format.space_after = Pt(1)
        anchor.paragraph_format.line_spacing = 1.0
        anchor.paragraph_format.left_indent = Cm(0.8)
        anchor.paragraph_format.first_line_indent = Cm(-0.8)
    for p in examples:
        delete(p._p)
    unused = set(REFS) - set(ORDER)
    assert not unused, f"uncited references: {unused}"

    widths = {
        2: [4.5, 11.5], 3: [3.0, 4.5, 8.5], 4: [3.0, 5.0, 4.5, 3.5], 5: [6.0, 6.0, 4.0],
        6: [0.9, 4.2, 6.4, 1.6, 2.9], 7: [1.3, 3.8, 4.0, 3.2, 3.7], 8: [2.6, 4.0, 3.9, 5.5],
        9: [4.6, 4.0, 2.2, 1.9, 3.3], 10: [1.1, 1.5, 3.8, 3.5, 4.4, 1.7],
        11: [5.8, 2.3, 0.95, 0.95, 0.95, 0.95, 0.95, 3.15], 12: [3.4, 1.8, 1.4, 7.0, 2.4],
        13: [4.5, 11.5], 14: [3.0, 7.3, 3.8, 1.9],
    }
    for i, w in widths.items():
        set_widths(T[i], w)
    set_widths(ph, [16 / 3] * 3)
    for tbl in doc.tables:
        for row in tbl.rows:
            trPr = row._tr.get_or_add_trPr()
            if trPr.find(qn("w:cantSplit")) is None:
                trPr.append(OxmlElement("w:cantSplit"))
            for c in row.cells:
                for cp in c.paragraphs:
                    pf = cp.paragraph_format
                    if row._index == 0:
                        pf.keep_with_next = True
                    pf.space_before = pf.space_after = Pt(0)
                    pf.line_spacing = 1.0

    # Remaining italic guidance notes.
    for p in list(doc.paragraphs):
        txt = p.text.strip()
        if not txt or txt.startswith(("Figure", "Table")):
            continue
        runs = [r for r in p.runs if r.text.strip()]
        if runs and all(r.italic for r in runs):
            delete(p._p)

    left = [p.text for p in doc.paragraphs if re.search(r"\[(Write|Insert|Theme|Sub-system|…|One sentence)", p.text)]
    assert not left, left
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUTPUT))
    print("Saved", OUTPUT, "| references:", len(ORDER))


if __name__ == "__main__":
    main()
