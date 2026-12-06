#!/usr/bin/env python3
"""Build docs/Foreman-pitch-deck.pptx (16:9, dark, Foreman brand).

Tooling only: builds the pitch deck. Foreman itself stays Python-stdlib-only.
Requires: python-pptx. Output: docs/Foreman-pitch-deck.pptx (+ PDF via soffice).
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
try:
    from pptx.enum.line import MSO_LINE_DASH_STYLE as DASH
except Exception:
    DASH = None

# ---- palette (matches dashboard/index.html) ----
BG     = RGBColor(0x0F, 0x11, 0x14)
PANEL  = RGBColor(0x17, 0x1A, 0x1F)
PANEL2 = RGBColor(0x1D, 0x21, 0x27)
CODEBG = RGBColor(0x12, 0x15, 0x1A)
LINE   = RGBColor(0x2A, 0x2F, 0x37)
TEXT   = RGBColor(0xE8, 0xE6, 0xE1)
MUTE   = RGBColor(0x9A, 0xA0, 0xA8)
DIM    = RGBColor(0x6D, 0x73, 0x7C)
ACC    = RGBColor(0xFF, 0x8A, 0x2A)
ACC2   = RGBColor(0xFF, 0xB0, 0x66)
OK     = RGBColor(0x58, 0xC4, 0x8A)
OKT    = RGBColor(0x7F, 0xE0, 0xAE)
WARN   = RGBColor(0xF0, 0xC0, 0x4A)
BAD    = RGBColor(0xEF, 0x6A, 0x5B)
BADT   = RGBColor(0xFF, 0x9D, 0x90)
GATEBG = RGBColor(0x20, 0x19, 0x12)
GATELN = RGBColor(0x6B, 0x45, 0x20)

SANS = "Noto Sans"
MONO = "Noto Sans Mono"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
SW, SH = 13.333, 7.5

def slide():
    s = prs.slides.add_slide(BLANK)
    r = rect(s, 0, 0, SW, SH, fill=BG)
    r.line.fill.background()
    return s

def rect(s, x, y, w, h, fill=None, line=None, line_w=0.75, rounded=False, radius=0.06, dash=None):
    shp = s.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        try: shp.adjustments[0] = radius
        except Exception: pass
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid(); shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line; shp.line.width = Pt(line_w)
        if dash is not None and DASH is not None:
            shp.line.dash_style = dash
    shp.shadow.inherit = False
    return shp

def text(s, x, y, w, h, runs, size=14, color=TEXT, bold=False, font=SANS,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=None, line_spacing=None):
    """runs: str, or list of paragraphs; each paragraph is list of (txt, overrides-dict)."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    if isinstance(runs, str):
        runs = [[(runs, {})]]
    first = True
    for para in runs:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        if line_spacing: p.line_spacing = line_spacing
        for txt, ov in para:
            r = p.add_run(); r.text = txt
            f = r.font
            f.size = Pt(ov.get("size", size))
            f.bold = ov.get("bold", bold)
            f.color.rgb = ov.get("color", color)
            f.name = ov.get("font", font)
            sp = ov.get("spacing", spacing)
            if sp is not None:
                f._rPr.set("spc", str(int(sp * 100)))
    return tb

def kicker(s, txt, x=0.9, y=0.62, color=ACC):
    text(s, x, y, 9, 0.3, txt.upper(), size=11, color=color, font=MONO, bold=True, spacing=2.2)

def headline(s, txt, x=0.9, y=0.95, w=11.5, size=27):
    text(s, x, y, w, 1.1, txt, size=size, bold=True, line_spacing=1.05)

def footer(s, n):
    text(s, 0.9, 7.08, 10.5, 0.3,
         "FOREMAN · Kaya AI Grand Challenge · Track 03 Vertical Agents · all sample data is synthetic",
         size=8.5, color=DIM, font=MONO)
    text(s, 12.35, 7.08, 0.5, 0.3, str(n), size=8.5, color=DIM, font=MONO, align=PP_ALIGN.RIGHT)

def house_mark(s, x, y, size, color=ACC):
    """The Foreman roof mark, same polygon as the dashboard SVG (viewBox 24)."""
    pts = [(12,2),(22,9),(22,22),(16,22),(16,14),(8,14),(8,22),(2,22),(2,9)]
    scale = Emu(Inches(size)) / 24
    ox, oy = Inches(x) / scale, Inches(y) / scale
    loc = [(ox + px, oy + py) for px, py in pts]
    fb = s.shapes.build_freeform(loc[0][0], loc[0][1], scale=scale)
    fb.add_line_segments(loc[1:], close=True)
    shp = fb.convert_to_shape()
    shp.fill.solid(); shp.fill.fore_color.rgb = color
    shp.line.fill.background(); shp.shadow.inherit = False
    return shp

def wordmark(s, x, y, mark=0.42, font_size=22, sub=None):
    house_mark(s, x, y + 0.02, mark)
    text(s, x + mark + 0.18, y - 0.06, 6.5, 0.65,
         [[("FORE", {"color": TEXT}), ("MAN", {"color": ACC})]],
         size=font_size, bold=True, spacing=3.0)
    if sub:
        text(s, x + mark + 0.22, y + mark*0.92, 8, 0.3, sub, size=10.5, color=MUTE)

def envelope(s, x, y, w=0.34, h=0.24, body=ACC, flap=RGBColor(0xB3,0x5A,0x10)):
    rect(s, x, y, w, h, fill=body, rounded=True, radius=0.18)
    scale = Emu(Inches(w)) / 24
    ox, oy = Inches(x) / scale, Inches(y) / scale
    loc = [(ox, oy), (ox + 24, oy), (ox + 12, oy + 12)]
    fb = s.shapes.build_freeform(loc[0][0], loc[0][1], scale=scale)
    fb.add_line_segments(loc[1:], close=True)
    shp = fb.convert_to_shape()
    shp.fill.solid(); shp.fill.fore_color.rgb = flap
    shp.line.fill.background(); shp.shadow.inherit = False

def arrow(s, x, y, w=0.26, h=0.20, color=DIM):
    shp = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid(); shp.fill.fore_color.rgb = color
    shp.line.fill.background(); shp.shadow.inherit = False
    return shp

def card_title_body(s, x, y, w, h, title, body, title_color=ACC2, title_font=MONO, tsize=13, bsize=12):
    rect(s, x, y, w, h, fill=PANEL, line=LINE, rounded=True, radius=0.07)
    text(s, x+0.22, y+0.18, w-0.44, 0.35, title, size=tsize, color=title_color, font=title_font, bold=True)
    text(s, x+0.22, y+0.58, w-0.44, h-0.75, body, size=bsize, color=MUTE, line_spacing=1.15)

# ================= S1: title =================
s = slide()
rect(s, 0, 0, 0.14, SH, fill=ACC)
wordmark(s, 0.95, 1.85, mark=0.62, font_size=40)
text(s, 0.98, 2.75, 10.8, 1.2,
     "Eight procurement specialists that Amber can rely on, without a person checking every answer",
     size=21, color=MUTE, line_spacing=1.2)
text(s, 0.98, 4.05, 11, 0.35, "KAYA AI GRAND CHALLENGE · TRACK 03: VERTICAL AGENTS · ROUND 1",
     size=12.5, color=ACC2, font=MONO, bold=True, spacing=1.5)
tb = rect(s, 0.98, 4.75, 6.4, 0.85, fill=PANEL, line=ACC, rounded=True, radius=0.12,
          dash=(DASH.DASH if DASH else None))
text(s, 1.25, 4.93, 6.0, 0.55,
     [[("TEAM PLACEHOLDER", {"color": ACC, "font": MONO, "bold": True, "size": 10.5, "spacing": 1.5})],
      [("Team names and affiliations to be added by the team before submitting", {"color": MUTE, "size": 11.5})]],
     line_spacing=1.25)
footer(s, 1)

# ================= S2: problem =================
s = slide()
kicker(s, "The problem")
headline(s, "A late switchgear or one missed exclusion costs weeks.\nThe checking is still done by hand.")
cards = [
    ("Bids don't cover the same scope", "One bid leaves out freight, another never mentions training. The cheapest number is not the cheapest bid."),
    ("Submittals hide deviations", "50 kA instead of 65 kA, aluminum instead of copper, a warranty line that isn't there."),
    ("Delivery dates are promises, not facts", "Each vendor has a history of slipping. Nobody weighs the promise against it."),
    ("Agents can't rely on guesses", "A made-up vendor or a number with no source is worse than no answer."),
]
for i, (t, b) in enumerate(cards):
    x = 0.9 + (i % 2) * 5.95
    y = 2.35 + (i // 2) * 2.05
    card_title_body(s, x, y, 5.7, 1.8, t, b, title_color=TEXT, title_font=SANS, tsize=15, bsize=12.5)
    rect(s, x, y, 0.09, 1.8, fill=ACC)
footer(s, 2)

# ================= S3: suite =================
s = slide()
kicker(s, "The suite")
headline(s, "Eight specialists, one shared envelope. Six hand work to each other.")
suite = [
    ("spec_compliance", "Submittal vs spec, line by line. Units converted. Supplier exceptions surfaced."),
    ("bid_leveling", "One common scope. Hidden gaps priced only from other bids. Risky terms flagged."),
    ("lead_time", "p10 / p50 / p90 from purchase history. Refuses when history is thin."),
    ("delivery_risk", "Chance each open PO lands after need-on-site, from the vendor's own slips."),
    ("vendor_prequal", "Pass / flag / fail with evidence. No evidence means unknown, never pass."),
    ("product_discovery", "True equivalents from a supplied catalogue, with shortfalls explained."),
    ("schedule_risk", "Which late POs move the project end date: critical path plus a seeded Monte Carlo."),
    ("vendor_discovery", "Real companies from fetched web pages, quotes checked. Leads for a person to verify."),
]
for i, (t, b) in enumerate(suite):
    x = 0.9 + (i % 4) * 2.93
    y = 2.3 + (i // 4) * 2.0
    card_title_body(s, x, y, 2.78, 1.8, t, b, tsize=11.5, bsize=10.5)
    if i >= 6:
        rect(s, x, y, 2.78, 0.05, fill=ACC)
text(s, 0.9, 6.35, 11.5, 0.35,
     "The first six run as one conductor workflow. All eight run on their own as an MCP tool or HTTP call.",
     size=12, color=MUTE)
footer(s, 3)

# ================= S4: envelope hero diagram =================
s = slide()
kicker(s, "The envelope")
headline(s, "Work passes between the specialists as one envelope, and stops at a person")
nodes = ["prequal", "compliance", "leveling", "lead_time", "delivery_risk", "discovery †", "award memo"]
nw, nh, ny = 1.42, 0.72, 3.05
x = 0.9
centers = []
for i, n in enumerate(nodes):
    last = i == len(nodes) - 1
    rect(s, x, ny, nw, nh, fill=(PANEL2 if last else PANEL),
         line=(ACC if last else LINE), line_w=1.4 if last else 0.75, rounded=True, radius=0.14)
    text(s, x, ny + 0.16, nw, 0.45, n, size=11 if len(n) < 12 else 9.5,
         color=(ACC2 if last else TEXT), font=MONO, bold=True, align=PP_ALIGN.CENTER)
    centers.append((x, x + nw))
    if i < len(nodes) - 1:
        arrow(s, x + nw + 0.05, ny + nh/2 - 0.09, w=0.24, h=0.18)
    x += nw + 0.33
# envelope chips riding above the arrows
for i in (0, 2, 4):
    ex = centers[i][1] + 0.07
    envelope(s, ex, ny - 0.60, w=0.40, h=0.28)
text(s, 0.9, ny - 1.08, 9.5, 0.3, "foreman.v1 envelope: same JSON shape in and out of every specialist",
     size=10.5, color=DIM, font=MONO)
text(s, centers[5][0] - 0.35, ny + nh + 0.14, 2.1, 0.3, "† only when needed",
     size=9.5, color=DIM, font=MONO)
# human gate
gy = 4.85
rect(s, 0.9, gy, 11.53, 0.95, fill=GATEBG, line=GATELN, line_w=1.4, rounded=True, radius=0.10)
text(s, 1.25, gy + 0.16, 3.2, 0.3, "HUMAN GATE", size=12, color=ACC, font=MONO, bold=True, spacing=2.0)
text(s, 1.25, gy + 0.47, 7.6, 0.4, "Approve awarding to Voltara?", size=16, bold=True)
text(s, 7.6, gy + 0.16, 4.7, 0.7,
     "The award cannot be undone, so the conductor stops here and waits. Approving only drafts the notice. Foreman never sends anything itself.",
     size=11, color=MUTE, line_spacing=1.15)
# down arrow from award memo into gate
arrow(s, centers[6][0] + nw/2 - 0.13, ny + nh + 0.42, w=0.26, h=0.2, color=ACC).rotation = 90
# captions
caps = ["Every finding cites doc + line + quote", "Confidence on every finding and every run", "Unsure means needs_human, never a guess"]
for i, c in enumerate(caps):
    cx = 0.9 + i * 3.95
    rect(s, cx, 6.25, 3.7, 0.52, fill=PANEL, line=LINE, rounded=True, radius=0.22)
    text(s, cx + 0.25, 6.39, 3.3, 0.3, c, size=10.5, color=MUTE)
footer(s, 4)

# ================= S5: trust contract =================
s = slide()
kicker(s, "Trust contract")
headline(s, "Every answer carries its source, a confidence, and a way to hand it to a person")
bullets = [
    "Every finding cites its document, line and quoted text",
    "A finding with no source is withheld, and forces a human handoff",
    "Confidence on every finding and every run",
    "Unsure means needs_human, never a guess. Only supplied files can produce vendors, products and prices",
]
yy = 2.45
for b in bullets:
    text(s, 0.95, yy, 0.3, 0.3, "•", size=15, color=ACC, bold=True)
    text(s, 1.3, yy, 5.1, 0.9, b, size=13.5, color=TEXT, line_spacing=1.2)
    yy += 1.06
# JSON panel
jx, jy, jw, jh = 6.85, 2.3, 5.55, 4.35
rect(s, jx, jy, jw, jh, fill=CODEBG, line=LINE, rounded=True, radius=0.05)
rect(s, jx, jy, 0.07, jh, fill=ACC)
text(s, jx+0.3, jy+0.16, jw-0.5, 0.3, "foreman.v1", size=10, color=DIM, font=MONO, bold=True, spacing=1.5)
K, S_, N, P = ACC2, OKT, WARN, RGBColor(0xBD, 0xB9, 0xB1)  # key, string, number, punct
jl = [
    [("{", {"color": P})],
    [("  \"schema\": ", {"color": K}), ("\"foreman.v1\"", {"color": S_}), (",", {"color": P})],
    [("  \"agent\": ", {"color": K}), ("\"bid_leveling\"", {"color": S_}), (",", {"color": P})],
    [("  \"status\": ", {"color": K}), ("\"ok\"", {"color": S_}), (",", {"color": P})],
    [("  \"confidence\": ", {"color": K}), ("0.75", {"color": N}), (",", {"color": P})],
    [("  \"findings\": ", {"color": K}), ("[{", {"color": P})],
    [("    \"claim\": ", {"color": K}), ("\"Voltara excludes site commissioning (S5)\"", {"color": S_}), (",", {"color": P})],
    [("    \"sources\": ", {"color": K}), ("[{", {"color": P})],
    [("      \"doc\": ", {"color": K}), ("\"bids/Voltara.txt\"", {"color": S_}), (",", {"color": P})],
    [("      \"locator\": ", {"color": K}), ("\"line 16\"", {"color": S_}), (",", {"color": P})],
    [("      \"quote\": ", {"color": K}), ("\"- Field testing and commissioning by others\"", {"color": S_})],
    [("    }]", {"color": P})],
    [("  }],", {"color": P})],
    [("  \"handoff\": ", {"color": K}), ("{ \"required\": ", {"color": P}), ("false", {"color": N}), (", \"reasons\": [] }", {"color": P}), (",", {"color": P})],
    [("  \"run\": ", {"color": K}), ("{ \"models\": [], \"cost_usd\": ", {"color": P}), ("0.0", {"color": N}), (" }", {"color": P})],
    [("}", {"color": P})],
]
text(s, jx+0.3, jy+0.52, jw-0.55, jh-0.7, jl, size=10.5, font=MONO, line_spacing=1.28)
footer(s, 5)

# ================= S6: demo bid leveling =================
s = slide()
kicker(s, "Demo: bid leveling")
headline(s, "The cheapest bid was out. The second cheapest left out freight and commissioning.")
scope = [
    ("Main switchboard assembly", ("i", "i", "i")),
    ("Metering and monitoring package", ("i", "i", "i")),
    ("Factory witness testing", ("i", "i", "i")),
    ("Freight to site", ("i", "i", "e")),
    ("Site commissioning", ("i", "i", "e")),
    ("Spare parts kit", ("i", "i", "i")),
    ("Operator training", ("i", "i", "n")),
]
vendors = ["Calder", "Northgrid", "Voltara"]
rows = len(scope) + 3
tblshape = s.shapes.add_table(rows, 4, Inches(0.9), Inches(2.35), Inches(6.3), Inches(4.3))
tbl = tblshape.table
tbl.first_row = False; tbl.horz_banding = False
tbl.columns[0].width = Inches(3.1)
for c in range(1, 4):
    tbl.columns[c].width = Inches(1.05)
def cellset(r, c, txt, color=TEXT, bold=False, fill=PANEL, size=10.5, align=PP_ALIGN.LEFT, mono=False):
    cell = tbl.cell(r, c)
    cell.fill.solid(); cell.fill.fore_color.rgb = fill
    cell.margin_left = Inches(0.08); cell.margin_right = Inches(0.05)
    cell.margin_top = Inches(0.03); cell.margin_bottom = Inches(0.03)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = cell.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.alignment = align
    run = p.add_run(); run.text = txt
    run.font.size = Pt(size); run.font.bold = bold; run.font.color.rgb = color
    run.font.name = MONO if mono else SANS
cellset(0, 0, "SCOPE", DIM, True, PANEL2, 9, mono=True)
for c, v in enumerate(vendors):
    cellset(0, c+1, v.upper(), DIM, True, PANEL2, 9, PP_ALIGN.CENTER, mono=True)
glyph = {"i": ("✓", OKT), "e": ("✗", BADT), "n": ("–", WARN)}
for r, (label, marks) in enumerate(scope, start=1):
    cellset(r, 0, label, RGBColor(0xCF,0xCC,0xC6), size=10.5)
    for c, m in enumerate(marks):
        g, col = glyph[m]
        cellset(r, c+1, g, col, True, PANEL, 11, PP_ALIGN.CENTER)
cellset(len(scope)+1, 0, "Quoted base", TEXT, True, PANEL2, 10)
for c, v in enumerate(["544,500", "477,500", "468,500"]):
    cellset(len(scope)+1, c+1, v, TEXT, False, PANEL2, 10.5, PP_ALIGN.CENTER, mono=True)
cellset(len(scope)+2, 0, "Leveled (gaps priced from other bids)", TEXT, True, PANEL2, 10)
for c, v in enumerate(["544,500", "477,500", "515,000"]):
    cellset(len(scope)+2, c+1, v, ACC2 if c == 2 else TEXT, c == 2, PANEL2, 10.5, PP_ALIGN.CENTER, mono=True)
findings = [
    [("Northgrid, 477,500: out. ", {"bold": True}), ("50 kA vs 65 kA spec, aluminum bus, 12-month warranty, price validity ended 2026-12-02.", {"color": MUTE})],
    [("Voltara, 468,500 quoted: ", {"bold": True}), ("excludes freight and commissioning, silent on training. Levels to 515,000 using the other bids' own prices.", {"color": MUTE})],
    [("Calder, 544,500: ", {"bold": True}), ("complete, but carries escalation, no liquidated damages, and a clock that starts after submittal approval.", {"color": MUTE})],
    [("Recommendation: Voltara, with the gaps listed.", {"bold": True, "color": ACC2})],
]
yy = 2.5
for f in findings:
    text(s, 7.6, yy, 0.3, 0.3, "•", size=15, color=ACC, bold=True)
    text(s, 7.95, yy, 4.55, 1.0, [f], size=12.5, line_spacing=1.25)
    yy += 1.08
footer(s, 6)

# ================= S7: demo award memo (dashboard shot) =================
s = slide()
kicker(s, "Demo: the award memo")
headline(s, "Ten risks, each with a source you can open. The lead-time check is the one that matters.")
s.shapes.add_picture("/tmp/kaya_in/docs/deck/assets/hero.png", Inches(0.9), Inches(2.45), width=Inches(8.35))
s.shapes.add_picture("/tmp/kaya_in/docs/deck/assets/gate.png", Inches(0.9), Inches(4.78), width=Inches(4.1))
text(s, 5.2, 4.9, 4.05, 1.4,
     "Live dashboard, same run: the memo above, the approval gate below. Every risk on the page opens to its source line; the gate is the only step that cannot be undone.",
     size=11, color=DIM, line_spacing=1.25)
notes = [
    "Quote says 38 weeks. This vendor's own history says 38.7 typical and 46.2 at p90, so p90 arrival (2027-10-26) is 41 days after the 2027-09-15 need-by date.",
    "The award itself carries a 75% chance of arriving late.",
    "Missing evidence is shown as missing: no financials for Voltara, no warranty line in its submittal.",
    "Confidence 0.60, and the memo says why.",
]
ys = [2.6, 3.95, 4.95, 5.95]
for n, yy in zip(notes, ys):
    rect(s, 9.6, yy + 0.07, 0.09, 0.62, fill=ACC)
    text(s, 9.87, yy, 2.9, 1.1, n, size=11.5, color=MUTE, line_spacing=1.2)
footer(s, 7)

# ================= S8: conductor decision logic =================
s = slide()
kicker(s, "The conductor")
headline(s, "Six rules the conductor applies, in code, on every run")
rules = [
    ("A specialist is not sure", "Its reasons go into the memo as open questions. The run continues; the award stays gated."),
    ("A finding has no source", "It is withheld and forces a human handoff. Missing evidence is shown as missing."),
    ("A bid breaks the spec or has lapsed", "It is still leveled and shown, but out of the recommendation, with the reason."),
    ("Vendor history says p90 lands after need-by", "A high risk is added with the days late. The quoted lead time does not override it."),
    ("A step already finished with the same inputs", "It is skipped on restart. After a crash nothing runs twice."),
    ("The award step is next", "Always stop. Approving only drafts the notice. Foreman never sends it."),
]
for i, (cond, then) in enumerate(rules):
    x = 0.9 + (i % 2) * 5.95
    y = 2.3 + (i // 2) * 1.42
    gate = i == 5
    rect(s, x, y, 5.7, 1.25, fill=(GATEBG if gate else PANEL), line=(GATELN if gate else LINE), line_w=(1.4 if gate else 0.75), rounded=True, radius=0.09)
    rect(s, x + 0.2, y + 0.18, 0.52, 0.28, fill=PANEL2, line=ACC, rounded=True, radius=0.3)
    text(s, x + 0.2, y + 0.205, 0.52, 0.25, "IF", size=9.5, color=ACC, font=MONO, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + 0.85, y + 0.17, 4.7, 0.35, cond, size=12.5, bold=True)
    rect(s, x + 0.2, y + 0.68, 0.52, 0.28, fill=PANEL2, line=OKT, rounded=True, radius=0.3)
    text(s, x + 0.2, y + 0.705, 0.52, 0.25, "THEN", size=9, color=OKT, font=MONO, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + 0.85, y + 0.62, 4.7, 0.6, then, size=11, color=MUTE, line_spacing=1.15)
text(s, 0.9, 6.62, 11.5, 0.3, "Every action is logged to actions.jsonl: each step, each specialist call, each gate decision.",
     size=10.5, color=DIM, font=MONO)
footer(s, 8)

# ================= S9: proof =================
s = slide()
kicker(s, "Proof and build quality")
headline(s, "Easy to run, fast, free, and measured against real documents, weak numbers included")
stats = [
    ("62", "tests: units, sources, restart, gate, MCP, ingest"),
    ("~40 ms", "full six-specialist Alpha workflow, laptop CPU"),
    ("$0", "per run. No model is required"),
    ("0", "packages to install. Python 3.10+"),
]
for i, (v, l) in enumerate(stats):
    x = 0.9 + i * 2.95
    rect(s, x, 2.4, 2.7, 1.5, fill=PANEL, line=LINE, rounded=True, radius=0.08)
    text(s, x, 2.62, 2.7, 0.6, v, size=28, bold=True, color=ACC2, font=MONO, align=PP_ALIGN.CENTER)
    text(s, x + 0.2, 3.32, 2.3, 0.55, l, size=10, color=MUTE, align=PP_ALIGN.CENTER, line_spacing=1.15)
bullets = [
    "Bravo (generator set, different labels and units such as dBA) and Charlie (laptops) run on the same code, to show it is not tuned to one example",
    "Runs fully offline: private deployment by construction, one command: python -m foreman serve",
    "MCP server on stdio. Optional local-model narration hook, off by default, never changes numbers",
    "Real-document eval: 39 public documents. Held-out spec checks: 7 of 23, then 11 of 23 on a second set. Published as is in the README",
    "Sample data is synthetic, generated with a fixed seed, and labelled as such",
]
yy = 4.2
for b in bullets:
    text(s, 0.95, yy, 0.3, 0.3, "•", size=14, color=ACC, bold=True)
    text(s, 1.3, yy, 10.8, 0.5, b, size=12, color=MUTE)
    yy += 0.5
footer(s, 9)

# ================= S10: limits =================
s = slide()
kicker(s, "Honest limits and what Round 2 adds")
headline(s, "What it does not do yet")
text(s, 0.9, 2.25, 3, 0.3, "TODAY", size=11, color=BADT, font=MONO, bold=True, spacing=2.0)
today = [
    "Reads 'label: value' text and the bid layout. PDFs are converted first; scanned PDFs are not read. Messy input becomes unclear or missing, not a guess.",
    "Matching uses a small domain vocabulary plus token overlap. It does not reach useful accuracy on deviations in new document families (0 of 12 on dev and seen).",
    "Bid rules transfer poorly to new quote formats: 15 of 27 scope items on second-set held-out bids, 41 of 54 on dev (before/after disclosed).",
    "Ranges are empirical quantiles of supplied history, not a forecast. No live ERP, email or schedule connectors; the award notice is a draft.",
]
yy = 2.7
for b in today:
    text(s, 0.95, yy, 0.3, 0.3, "•", size=13, color=BADT, bold=True)
    text(s, 1.3, yy, 5.1, 1.0, b, size=11, color=MUTE, line_spacing=1.2)
    yy += 1.02
text(s, 6.85, 2.25, 3, 0.3, "NEXT", size=11, color=OKT, font=MONO, bold=True, spacing=2.0)
nxt = [
    "Better held-out accuracy on non-switchboard documents, and a larger multi-annotator eval set",
    "Extraction with a model larger than 1.5B, wrapped in the same source and confidence checks",
    "Running the MCP server inside a real host application, and live connectors",
    "PDF support in vendor discovery; leads stay for a person to verify",
]
yy = 2.7
for b in nxt:
    text(s, 6.9, yy, 0.3, 0.3, "•", size=13, color=OKT, bold=True)
    text(s, 7.25, yy, 4.9, 1.0, b, size=11.5, color=MUTE, line_spacing=1.2)
    yy += 1.02
footer(s, 10)

prs.save("/tmp/kaya_in/docs/Foreman-pitch-deck.pptx")
print("saved", len(prs.slides.__iter__.__self__._sldIdLst), "slides")
