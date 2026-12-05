#!/usr/bin/env python3
"""Build the BrighterWorks presentation deck (16:9 PowerPoint)."""

import io
import tempfile
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
FIG = ROOT / "figures"
OUT = ROOT / "brighterworks_slides.pptx"

RED = RGBColor(0xB9, 0x1C, 0x1C)
DARK = RGBColor(0x11, 0x18, 0x27)
GRAY = RGBColor(0x6B, 0x72, 0x80)
LIGHT = RGBColor(0xF3, 0xF4, 0xF6)
PALE = RGBColor(0xFE, 0xE2, 0xE2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x16, 0xA3, 0x4A)

FONT = "Arial"
W, H = 13.333, 7.5

prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]
PAGE = [0]


def slide():
    PAGE[0] += 1
    return prs.slides.add_slide(BLANK)


def bg(s, color=DARK):
    fill = s.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def rect(s, x, y, w, h, fill=WHITE, line=None, radius=None, shape=MSO_SHAPE.RECTANGLE):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius is not None else shape
    sh = s.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(1)
    if radius is not None:
        sh.adjustments[0] = radius
    sh.shadow.inherit = False
    return sh


def text(s, value, x, y, w, h, size=18, color=DARK, bold=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False,
         line_spacing=1.05, font=FONT, link=None, link_color=None):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.text = value
    p.alignment = align
    p.line_spacing = line_spacing
    p.font.name = font
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.italic = italic
    p.font.color.rgb = color
    if link:
        run = p.runs[0]
        run.hyperlink.address = link
        run.font.underline = True
        run.font.color.rgb = link_color or color
    return tb


def bullets(s, items, x, y, w, h, size=16, color=DARK, space=7):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = item
        p.font.name = FONT
        p.font.size = Pt(size)
        p.font.color.rgb = color
        p.line_spacing = 1.05
        p.space_after = Pt(space)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(Inches(0.30)))
        pPr.set("indent", str(-Inches(0.30)))
        buClr = pPr.makeelement(qn("a:buClr"), {})
        srgb = buClr.makeelement(qn("a:srgbClr"), {"val": "B91C1C"})
        buClr.append(srgb)
        pPr.append(buClr)
        pPr.append(pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
        pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "•"}))
    return tb


def header(s, kicker, title):
    text(s, kicker.upper(), 0.7, 0.35, 11.8, 0.28, 11, RED, True)
    text(s, title, 0.7, 0.62, 11.9, 0.72, 29, DARK, True, line_spacing=0.95)
    rect(s, 0.7, 1.36, 1.05, 0.055, RED)


def footer(s, n=None):
    num = PAGE[0]
    rect(s, 0.7, 7.05, 11.93, 0.012, RGBColor(0xE5, 0xE7, 0xEB))
    text(s, "BrighterWorks  |  Group 8, 24, 25", 0.7, 7.12, 6.0, 0.2, 9, GRAY)
    text(s, f"{num:02d}", 11.9, 7.12, 0.7, 0.2, 9, GRAY, align=PP_ALIGN.RIGHT)


def footer_dark(s):
    num = PAGE[0]
    rect(s, 0.7, 7.05, 11.93, 0.012, RGBColor(0x2C, 0x35, 0x45))
    text(s, "BrighterWorks  |  Group 8, 24, 25", 0.7, 7.12, 6.0, 0.2, 9,
         RGBColor(0x9C, 0xA3, 0xAF))
    text(s, f"{num:02d}", 11.9, 7.12, 0.7, 0.2, 9,
         RGBColor(0x9C, 0xA3, 0xAF), align=PP_ALIGN.RIGHT)


def card(s, x, y, w, h, fill=WHITE, line=RGBColor(0xE5, 0xE7, 0xEB)):
    return rect(s, x, y, w, h, fill, line, radius=0.06)


def image_fit(s, path, x, y, w, h, pad=0.10, backdrop=True, crop=None):
    if backdrop:
        card(s, x, y, w, h)
    img = Image.open(path)
    if crop:
        iw, ih = img.size
        l, t, r, b = crop
        img = img.crop((int(l * iw), int(t * ih), int(r * iw), int(b * ih)))
        stream = io.BytesIO()
        img.save(stream, format="PNG")
        stream.seek(0)
        source = stream
        iw, ih = img.size
    else:
        source = str(path)
        iw, ih = img.size
    bw, bh = w - 2 * pad, h - 2 * pad
    scale = min(bw / iw, bh / ih)
    nw, nh = iw * scale, ih * scale
    s.shapes.add_picture(source, Inches(x + (w - nw) / 2), Inches(y + (h - nh) / 2),
                         Inches(nw), Inches(nh))


def image_cover(s, path, x, y, w, h):
    iw, ih = Image.open(path).size
    pic = s.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    box_ratio = w / h
    img_ratio = iw / ih
    if img_ratio > box_ratio:
        excess = 1 - box_ratio / img_ratio
        pic.crop_left = excess / 2
        pic.crop_right = excess / 2
    else:
        excess = 1 - img_ratio / box_ratio
        pic.crop_top = excess / 2
        pic.crop_bottom = excess / 2


def _make_background(src, name, base, blend, blur=14, brightness=1.0,
                     size=(2400, 1350), crop=None, gradient=None, color=1.0,
                     fade_top=False, flip=False):
    img = Image.open(src).convert("RGB")
    if flip:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    if crop:
        iw, ih = img.size
        img = img.crop((int(crop[0] * iw), int(crop[1] * ih),
                        int(crop[2] * iw), int(crop[3] * ih)))
    tw, th = size
    ratio = max(tw / img.width, th / img.height)
    img = img.resize((round(img.width * ratio), round(img.height * ratio)),
                     Image.LANCZOS)
    left, top = (img.width - tw) // 2, (img.height - th) // 2
    img = img.crop((left, top, left + tw, top + th))
    img = img.filter(ImageFilter.GaussianBlur(blur))
    img = ImageEnhance.Brightness(img).enhance(brightness)
    img = ImageEnhance.Color(img).enhance(color)
    if gradient is None:
        img = Image.blend(Image.new("RGB", size, base), img, blend)
    else:
        mask = Image.new("L", (256, 1))
        mask.putdata([int(255 * (gradient[0] + (gradient[1] - gradient[0]) *
                                 (i / 255) ** 1.5)) for i in range(256)])
        img = Image.composite(img, Image.new("RGB", size, base),
                              mask.resize(size))
    if fade_top:
        veil = Image.new("L", (1, 256))
        veil.putdata([255 if i < 51 else
                      int(255 * max(0.0, 1 - (i - 51) / 36))
                      for i in range(256)])
        img = Image.composite(img, Image.new("RGB", size, (255, 255, 255)),
                              veil.resize(size))
    out = _BG_DIR / name
    img.save(out, "JPEG", quality=84)
    return out


def bg_photo(s, path):
    """Full-bleed, pre-muted image behind the slide content."""
    image_cover(s, path, 0, 0, W, H)


_BG_DIR = Path(tempfile.mkdtemp(prefix="bw-slide-bg-"))
_LIGHT_CACHE = {}


def bg_light(s, image):
    """Pale but recognisable screenshot wash, one distinct image per slide."""
    if image not in _LIGHT_CACHE:
        _LIGHT_CACHE[image] = _make_background(
            FIG / image, f"light-{Path(image).stem}.jpg", (255, 255, 255),
            0.18, blur=6, brightness=1.03, size=(1600, 900), color=0.9,
            fade_top=True)
    bg_photo(s, _LIGHT_CACHE[image])


def _dark_bg(image, name, blend=0.25, blur=18):
    return _make_background(FIG / image, name, (10, 15, 26), blend,
                            blur=blur, brightness=0.85, size=(1600, 900),
                            color=0.9)


BG_TITLE = _make_background(FIG / "about.png", "bg-title.jpg",
                            (10, 15, 26), 0.0, blur=26, brightness=0.55,
                            crop=(0.575, 0.49, 0.922, 1.0),
                            gradient=(0.08, 0.62))
BG_ROADMAP = _make_background(FIG / "home.png", "bg-roadmap.jpg",
                              (10, 15, 26), 0.0, blur=26, brightness=0.55,
                              crop=(0.588, 0.205, 0.912, 0.540),
                              gradient=(0.10, 0.66))
BG_CONCLUSION = _make_background(FIG / "home.png", "bg-conclusion.jpg",
                                 (10, 15, 26), 0.0, blur=24, brightness=0.52,
                                 crop=(0.60, 0.22, 0.89, 0.50), flip=True,
                                 gradient=(0.12, 0.60))
BG_THANKS = _make_background(FIG / "about.png", "bg-thanks.jpg",
                             (10, 15, 26), 0.0, blur=24, brightness=0.55,
                             crop=(0.575, 0.56, 0.79, 1.0), color=0.3,
                             gradient=(0.10, 0.58))


def chip(s, label, x, y, w, fill=PALE, color=RED):
    sh = rect(s, x, y, w, 0.36, fill, None, radius=0.5)
    tf = sh.text_frame
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.text = label
    p.alignment = PP_ALIGN.CENTER
    p.font.name = FONT
    p.font.size = Pt(11)
    p.font.bold = True
    p.font.color.rgb = color


def cell_border(cell, color="D5D8DE", width=0.75):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        old = tcPr.find(qn(tag))
        if old is not None:
            tcPr.remove(old)
    # schema order is lnL, lnR, lnT, lnB; insert each at the front
    for tag in ("a:lnB", "a:lnT", "a:lnR", "a:lnL"):
        ln = tcPr.makeelement(qn(tag), {"w": str(Pt(width)), "cap": "flat",
                                        "cmpd": "sng", "algn": "ctr"})
        fill = ln.makeelement(qn("a:solidFill"), {})
        fill.append(fill.makeelement(qn("a:srgbClr"), {"val": color}))
        ln.append(fill)
        ln.append(ln.makeelement(qn("a:prstDash"), {"val": "solid"}))
        tcPr.insert(0, ln)


def table(s, data, x, y, w, h, widths=None, header_fill=RED, size=13,
          header_h=0.46):
    rows, cols = len(data), len(data[0])
    shp = s.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shp.table
    tbl.first_row = True
    tbl.horz_banding = False
    if widths:
        for i, width in enumerate(widths):
            tbl.columns[i].width = Inches(width)
    body_h = (h - header_h) / (rows - 1) if rows > 1 else h
    for r, row in enumerate(data):
        tbl.rows[r].height = Inches(header_h if r == 0 else body_h)
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.margin_left = Inches(0.10)
            cell.margin_right = Inches(0.10)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = header_fill if r == 0 else (WHITE if r % 2 else LIGHT)
            cell_border(cell, "FFFFFF" if r == 0 else "D5D8DE", 1.0 if r == 0 else 0.75)
            p = cell.text_frame.paragraphs[0]
            p.text = str(value)
            p.font.name = FONT
            p.font.size = Pt(size)
            p.font.bold = r == 0
            p.font.color.rgb = WHITE if r == 0 else DARK
    return tbl


def shadow_card(s, x, y, w, h, line=None):
    rect(s, x + 0.06, y + 0.07, w, h, RGBColor(0xD6, 0xD9, 0xDF))
    return card(s, x, y, w, h, WHITE, line or RGBColor(0xD5, 0xD8, 0xDE))


def collage(s, x, y, w, h, main="home.png", lower="student-overview.png",
            phone="mobile-home.png"):
    """A tidy stack of real screenshots instead of a hard-cropped page."""
    shadow_card(s, x + 0.22, y + 0.38, w - 0.44, 3.42)
    image_fit(s, FIG / main, x + 0.30, y + 0.46, w - 0.60, 3.26, pad=0.06, backdrop=False)
    text(s, "PUBLIC PORTAL", x + 0.34, y + 0.14, 2.2, 0.2, 9, RGBColor(0x9C, 0xA3, 0xAF), True)
    shadow_card(s, x + 0.22, y + 4.05, 3.30, 2.95)
    image_fit(s, FIG / lower, x + 0.28, y + 4.11, 3.18, 2.83, pad=0.04, backdrop=False)
    shadow_card(s, x + 3.72, y + 4.05, 2.02, 2.95)
    image_fit(s, FIG / phone, x + 3.79, y + 4.12, 1.88, 2.81, pad=0.0, backdrop=False)


def stat(s, value, label, x, y, w=2.7, h=1.45, color=RED):
    card(s, x, y, w, h)
    text(s, value, x + 0.18, y + 0.18, w - 0.36, 0.55, 28, color, True)
    text(s, label, x + 0.18, y + 0.78, w - 0.36, 0.52, 11, GRAY, False)


# ---------------------------------------------------------------- 1. title
s = slide()
bg(s, DARK)
bg_photo(s, BG_TITLE)
# right-hand screenshot collage
collage(s, 7.15, 0, 6.18, 7.5)
rect(s, 7.15, 0, 0.08, 7.5, RED)
text(s, "COE 2105  ·  ENTREPRENEURSHIP PROJECT", 0.8, 1.35, 6.1, 0.3, 12, RED, True)
text(s, "BrighterWorks", 0.8, 1.72, 6.2, 0.95, 50, WHITE, True, line_spacing=0.9)
text(s, "A skills-to-opportunity matching platform with AI career guidance",
     0.8, 2.85, 5.9, 0.95, 21, RGBColor(0xD1, 0xD5, 0xDB), False, line_spacing=1.1)
rect(s, 0.8, 4.12, 1.1, 0.06, RED)
text(s, "COE 2105: Entrepreneurship  |  Department of Computer Science",
     0.8, 4.38, 5.9, 0.35, 12, RGBColor(0x9C, 0xA3, 0xAF))
text(s, "Group 8, 24, and 25", 0.8, 4.95, 5.9, 0.4, 16, WHITE, True)
text(s, "Lecturer: Dr. Margaret Nagwovuma", 0.8, 5.35, 5.9, 0.35, 13, RGBColor(0xD1, 0xD5, 0xDB))
text(s, "December 2026", 0.8, 6.55, 5.9, 0.3, 12, RGBColor(0x9C, 0xA3, 0xAF))

# ---------------------------------------------------------------- 2. agenda
s = slide()
bg(s, LIGHT)
bg_light(s, "placements.png")
header(s, "What we will cover", "From an assigned topic to a working platform")
agenda = [
    ("01", "The problem", "Why fragmented discovery, opaque matching, and weak billing matter."),
    ("02", "The response", "One platform with an internship portal and an early-career jobs portal."),
    ("03", "The dashboards", "Student, job seeker, employer, and placement-office workspaces."),
    ("04", "Matching, billing, and AI", "Explainable scores, server-priced plans, and an in-product career coach."),
    ("05", "Architecture and testing", "Domain-driven design, 247 tests, and measured latency."),
    ("06", "Sustainability and roadmap", "Revenue, costs, break-even, and the maintenance plan that follows."),
]
for i, (num, title, body) in enumerate(agenda):
    col, row = i % 2, i // 2
    x = 0.7 + col * 6.2
    y = 1.75 + row * 1.55
    card(s, x, y, 5.7, 1.25)
    circ = rect(s, x + 0.22, y + 0.28, 0.62, 0.62, RED, None, radius=0.5, shape=MSO_SHAPE.OVAL)
    tf = circ.text_frame
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.text = num
    p.alignment = PP_ALIGN.CENTER
    p.font.name = FONT
    p.font.size = Pt(13)
    p.font.bold = True
    p.font.color.rgb = WHITE
    text(s, title, x + 1.02, y + 0.18, 4.45, 0.3, 15, DARK, True)
    text(s, body, x + 1.02, y + 0.52, 4.45, 0.62, 10.5, GRAY, line_spacing=1.05)
footer(s, 2)

# ---------------------------------------------------------------- 3. assignment and team
s = slide()
bg(s, WHITE)
bg_light(s, "about.png")
header(s, "The assignment", "We were assigned a topic, and we built BrighterWorks")
text(s, "The topic", 0.7, 1.72, 5.6, 0.3, 12, RED, True)
text(s, "“Skills-to-opportunity matching platform with AI career guidance.”",
     0.7, 2.02, 5.7, 0.95, 20, DARK, True, line_spacing=1.05)
text(s, "We interpreted it as a platform that profiles student skills from projects, courses, and short assessments, then matches them to internships, gigs, and entry-level technology roles. We named the system BrighterWorks because the outcome we want is a clearer path from learning to work.",
     0.7, 3.18, 5.65, 1.9, 14.5, GRAY, line_spacing=1.14)
chip(s, "Assigned topic", 0.7, 5.25, 1.65)
chip(s, "Our name: BrighterWorks", 2.5, 5.25, 2.55)
text(s, "Groups 8, 24, and 25", 0.7, 5.85, 5.6, 0.3, 12, RED, True)
text(s, "Nine students from the Department of Computer Science, Makerere University.",
     0.7, 6.15, 5.6, 0.5, 12, GRAY)
table(s, [
    ["Group", "Members  ·  Student No.  ·  Reg. No."],
    ["8", "Sseremba Emmanuel William · 2400711336 · 24/U/11336/PS\nAyebare Atuhaire Eunice · 2400704071 · 24/U/04071/PS\nMirembo Aidah · 2400706836 · 24/U/06836/PS\nMuhereza Pius · 2400707101 · 24/U/07101/EV"],
    ["24", "Aroba Joseph · 2400703646 · 24/U/03646/EV\nKinda Kelsey Naluwafu · 2400705862 · 24/U/05862/PS\nNaluyima Pauline Oliver · 2400708847 · 24/U/08847/PS"],
    ["25", "Nantale Cecilia · 2400724555 · 24/U/24555/PS\nAkandwanaho Jonan · 2400703053 · 24/U/03053/PS"],
], 6.65, 1.72, 5.95, 3.55, widths=[0.85, 5.10], size=10.5, header_h=0.48)
text(s, "The three groups merged into one delivery team: product, frontend, backend, data, and documentation.", 6.65, 5.40, 5.9, 0.55, 11, GRAY, line_spacing=1.08)
text(s, "Lecturer: Dr. Margaret Nagwovuma", 6.65, 6.25, 5.9, 0.3, 11, RED, True)
footer(s, 3)

# ---------------------------------------------------------------- 4. problem
s = slide()
bg(s, LIGHT)
bg_light(s, "placement-detail.png")
header(s, "The problem", "Youth unemployment is also an information problem")
problems = [
    ("Fragmented discovery", "Students, graduates, and employers use disconnected channels, so opportunities and candidates are invisible to one another."),
    ("Opaque matching", "A single relevance score does not explain why a role was recommended or what the student should improve."),
    ("Weak billing integrity", "Plan changes and prices handled in the browser can be tampered with and leave no auditable ledger."),
    ("Limited visibility", "Administrators cannot inspect a payer's plan, usage, invoices, and reports in one place."),
    ("No sustainability model", "A demonstration that depends on volunteer maintenance stops serving students after the project ends."),
]
for i, (title, body) in enumerate(problems):
    y = 1.62 + i * 1.03
    circ = rect(s, 0.72, y + 0.07, 0.42, 0.42, RED, None, radius=0.5, shape=MSO_SHAPE.OVAL)
    tf = circ.text_frame
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.text = str(i + 1)
    p.alignment = PP_ALIGN.CENTER
    p.font.name = FONT
    p.font.size = Pt(11)
    p.font.bold = True
    p.font.color.rgb = WHITE
    text(s, title, 1.32, y, 5.1, 0.28, 14, DARK, True)
    text(s, body, 1.32, y + 0.30, 5.1, 0.62, 10.5, GRAY, line_spacing=1.05)
image_fit(s, FIG / "placements.png", 6.85, 1.65, 5.75, 4.95)
footer(s, 4)

# ---------------------------------------------------------------- 5. response
s = slide()
bg(s, WHITE)
bg_light(s, "mobile-home.png")
header(s, "The response", "One platform, two first-class portals")
text(s, "BrighterWorks is a Next.js and FastAPI platform that shares authentication, organisations, profiles, documents, notifications, applications, and billing across two portals.",
     0.7, 1.65, 5.7, 1.2, 15, DARK, line_spacing=1.12)
chip(s, "Internship Portal", 0.7, 3.0, 2.0)
chip(s, "Jobs Portal", 2.85, 3.0, 1.55)
text(s, "The Internship Portal serves students, universities, NGOs, government agencies, and companies. It carries eligibility rules, academic documents, learning outcomes, supervision, and institutional accountability.",
     0.7, 3.55, 5.6, 1.3, 12.5, GRAY, line_spacing=1.1)
text(s, "The Jobs Portal serves graduates and employers hiring for entry-level and early-career roles, with CVs, cover letters, and a lighter application flow.",
     0.7, 4.95, 5.6, 1.0, 12.5, GRAY, line_spacing=1.1)
text(s, "Both portals keep separate navigation and separate opportunity models, because an internship is not simply a job with a different label.",
     0.7, 6.05, 5.6, 0.65, 12.5, RED, True, line_spacing=1.1)
image_fit(s, FIG / "home.png", 6.8, 1.65, 5.8, 4.95)
footer(s, 5)

# ---------------------------------------------------------------- 6. case study
s = slide()
bg(s, LIGHT)
bg_light(s, "admin-placements.png")
header(s, "Case study", "The Makerere University placement office")
text(s, "Before BrighterWorks", 0.7, 1.62, 5.4, 0.3, 12, RED, True)
text(s, "Opportunities arrived by e-mail, WhatsApp, and printed notices. A placement officer re-typed each opportunity into a spreadsheet. Students queued for notices. Reports were compiled by copying rows, and there was no reliable audit trail.",
     0.7, 1.95, 5.55, 1.55, 12.5, GRAY, line_spacing=1.1)
text(s, "With BrighterWorks", 0.7, 3.65, 5.4, 0.3, 12, RED, True)
text(s, "The employer publishes the opportunity, the administrator reviews it, the matcher ranks students, and the placement office sees applications, verification, and outcomes in one dashboard. The walkthrough showed that eligibility filters and verified documents mattered more than raw application volume.",
     0.7, 3.98, 5.55, 1.75, 12.5, GRAY, line_spacing=1.1)
chip(s, "Before: spreadsheets", 0.7, 5.95, 2.15)
chip(s, "After: one shared record", 3.0, 5.95, 2.35)
image_fit(s, FIG / "admin-overview.png", 6.85, 1.65, 5.75, 4.95)
footer(s, 6)

# ---------------------------------------------------------------- 7. dashboard tour
s = slide()
bg(s, LIGHT)
bg_light(s, "signin.png")
header(s, "The dashboards", "Six workspaces, one shared record")
thumbnails = [
    ("Student  ·  Amina", "student-overview.png"),
    ("Job seeker  ·  Brian", "jobseeker-roles.png"),
    ("Employer  ·  Lumen Labs", "employer-overview.png"),
    ("Admin  ·  Makerere", "admin-overview.png"),
    ("Billing  ·  Student Plus", "student-billing.png"),
    ("Assistant  ·  Career coach", "student-chat.png"),
]
for i, (label, image) in enumerate(thumbnails):
    col, row = i % 3, i // 3
    x = 0.7 + col * 4.05
    y = 1.62 + row * 2.66
    card(s, x, y, 3.83, 2.45)
    text(s, label.upper(), x + 0.16, y + 0.13, 3.51, 0.24, 9.5, RED, True)
    image_fit(s, FIG / image, x + 0.12, y + 0.42, 3.59, 1.94, pad=0.03, backdrop=False)
footer(s)

# ---------------------------------------------------------------- 8. student
s = slide()
bg(s, WHITE)
bg_light(s, "student-pack.png")
header(s, "Student dashboard", "From profile to a tracked application")
image_fit(s, FIG / "student-overview.png", 0.7, 1.65, 6.35, 4.95)
text(s, "A student signs in, completes a profile with course, year, CGPA, university, and skills rated at beginner, intermediate, or advanced confidence. The dashboard shows matched opportunities, matched and missing skills, deadlines, and the application allowance.",
     7.3, 1.65, 5.25, 1.45, 12.5, GRAY, line_spacing=1.1)
text(s, "01  Profile and skills", 7.3, 3.25, 5.2, 0.3, 13, RED, True)
text(s, "Course, year, CGPA, university, and per-skill confidence.", 7.3, 3.55, 5.2, 0.5, 11.5, DARK)
text(s, "02  Explainable matches", 7.3, 4.12, 5.2, 0.3, 13, RED, True)
text(s, "Matched skills, missing skills, and the three fit flags.", 7.3, 4.42, 5.2, 0.5, 11.5, DARK)
text(s, "03  Apply and track", 7.3, 4.99, 5.2, 0.3, 13, RED, True)
text(s, "Build the pack, apply within the allowance, follow every stage.", 7.3, 5.29, 5.2, 0.5, 11.5, DARK)
footer(s)
# ---------------------------------------------------------------- 9. job seeker
s = slide()
bg(s, WHITE)
bg_light(s, "employer-placements.png")
header(s, "Job seeker dashboard", "Graduate roles, one application flow")
image_fit(s, FIG / "jobseeker-roles.png", 0.7, 1.65, 6.35, 2.55,
          crop=(0.0, 0.0, 1.0, 0.58))
card(s, 0.7, 4.45, 6.35, 1.55, LIGHT)
rect(s, 0.7, 4.45, 0.07, 1.55, RED)
text(s, "Pay, location, and closing date are stated before anyone applies.",
     0.98, 4.63, 5.85, 0.62, 15, DARK, True, line_spacing=1.05)
text(s, "Verified employers only. No anonymous listings.",
     0.98, 5.38, 5.8, 0.35, 11, GRAY)
text(s, "Job seekers and early-career employees see verified graduate roles with the organisation, location, pay, closing date, and a direct apply action. The same workspace tracks applications, saved roles, and messages.",
     7.3, 1.65, 5.25, 1.55, 12.5, GRAY, line_spacing=1.1)
text(s, "01  Browse", 7.3, 3.45, 5.2, 0.3, 13, RED, True)
text(s, "Verified employers, salary, location, and deadline on every role.", 7.3, 3.75, 5.2, 0.5, 11.5, DARK)
text(s, "02  Apply", 7.3, 4.32, 5.2, 0.3, 13, RED, True)
text(s, "CV, cover letter, portfolio links, and references in one flow.", 7.3, 4.62, 5.2, 0.5, 11.5, DARK)
text(s, "03  Track", 7.3, 5.19, 5.2, 0.3, 13, RED, True)
text(s, "Submitted, in review, accepted, rejected, or withdrawn.", 7.3, 5.49, 5.2, 0.5, 11.5, DARK)
chip(s, "Graduate roles", 7.3, 6.2, 1.5)
chip(s, "Saved roles", 8.92, 6.2, 1.25)
chip(s, "Applications", 10.3, 6.2, 1.4)
footer(s)

# ---------------------------------------------------------------- 10. matching and pack
s = slide()
bg(s, LIGHT)
bg_light(s, "student-overview.png")
header(s, "Matching and the application pack", "The ranking explains itself")
text(s, "The matcher combines skill coverage with course, grade, and availability fit. Skill confidence scales each contribution: beginner 0.5, intermediate 0.75, advanced 1.0. Unrated skills are fully counted so older profiles remain compatible.",
     0.7, 1.65, 5.55, 1.35, 12.5, GRAY, line_spacing=1.1)
text(s, "S = 100 (0.60C + 0.25Fc + 0.15Fg)", 0.7, 3.15, 5.5, 0.55, 22, RED, True)
text(s, "Internship weights. Gigs use 80/20, and entry-level roles use 50/30/20. The weights live in a policy object and can change without changing the scoring function.",
     0.7, 3.78, 5.55, 0.95, 11.5, GRAY, line_spacing=1.08)
text(s, "Every result carries matched skills, missing skills, the three fit flags, and an explanation. A missing skill becomes a study plan, not a rejection.",
     0.7, 4.9, 5.55, 0.95, 12, DARK, line_spacing=1.1)
chip(s, "Matched skills", 0.7, 6.0, 1.55)
chip(s, "Missing skills", 2.4, 6.0, 1.45)
chip(s, "Confidence", 4.0, 6.0, 1.25)
image_fit(s, FIG / "student-pack.png", 6.75, 1.65, 5.85, 4.95)
footer(s, 8)

# ---------------------------------------------------------------- 9. employer
s = slide()
bg(s, WHITE)
bg_light(s, "employer-applicants.png")
header(s, "Employer dashboard", "Publish, review, and decide with a verified shortlist")
image_fit(s, FIG / "employer-placements.png", 0.7, 1.65, 6.35, 4.95)
text(s, "An employer creates an organisation account, chooses a plan, and publishes an internship or job with duties, eligibility, documents, stipend, deadline, and slots. The posting enters an administrator review queue before it appears publicly.",
     7.3, 1.65, 5.25, 1.45, 12.5, GRAY, line_spacing=1.1)
text(s, "01  Publish", 7.3, 3.25, 5.2, 0.3, 13, RED, True)
text(s, "Duties, eligibility, documents, stipend, deadline, and slots.", 7.3, 3.55, 5.2, 0.5, 11.5, DARK)
text(s, "02  Review", 7.3, 4.12, 5.2, 0.3, 13, RED, True)
text(s, "Inspect profiles, verified documents, and applicant stages.", 7.3, 4.42, 5.2, 0.5, 11.5, DARK)
text(s, "03  Decide", 7.3, 4.99, 5.2, 0.3, 13, RED, True)
text(s, "Shortlist, interview, offer, and record the outcome.", 7.3, 5.29, 5.2, 0.5, 11.5, DARK)
footer(s, 9)

# ---------------------------------------------------------------- 10. billing
s = slide()
bg(s, LIGHT)
bg_light(s, "plans.png")
header(s, "Billing and plans", "Server-priced, invoice-first, and auditable")
text(s, "Prices are stored in cents on the server and are never accepted from the client. Checkout creates an invoice and a pending transaction, then returns either the in-app sandbox form or a Flutterwave hosted checkout.",
     0.7, 1.65, 5.55, 1.2, 12.5, GRAY, line_spacing=1.1)
text(s, "The client stores only a non-sensitive summary: method, brand, last four digits, cardholder, expiry, and phone last four. Full card numbers and CVCs never reach the API.",
     0.7, 2.98, 5.55, 1.0, 12.5, GRAY, line_spacing=1.1)
chip(s, "Free", 0.7, 4.12, 0.8)
chip(s, "Pro  $30/mo", 1.62, 4.12, 1.35)
chip(s, "Student Plus  $10/mo", 3.1, 4.12, 1.8)
chip(s, "Enterprise  custom", 0.7, 4.58, 1.9)
text(s, "Webhooks verify the provider signature. The amount comes from the stored invoice, not the request body. Duplicate events are idempotent, and the server returns the authoritative subscription so the client promotes the plan immediately.",
     0.7, 5.18, 5.55, 1.2, 11.5, DARK, line_spacing=1.08)
image_fit(s, FIG / "employer-billing.png", 6.75, 1.65, 5.85, 4.95)
footer(s)

# ---------------------------------------------------------------- 13. billing seats
s = slide()
bg(s, LIGHT)
bg_light(s, "employer-billing.png")
header(s, "Billing", "One ledger, seen from every seat")
text(s, "A student sees an allowance, a plan, and invoices. The placement office sees revenue, gateways, and every payer. Both views read the same server-priced ledger, so the numbers never drift.",
     0.7, 1.56, 11.9, 0.5, 13, GRAY, line_spacing=1.08)
text(s, "STUDENT  ·  STUDENT PLUS", 0.7, 2.06, 5.6, 0.24, 9.5, RED, True)
text(s, "PLACEMENT OFFICE  ·  ALL PAYERS", 6.75, 2.06, 5.9, 0.24, 9.5, RED, True)
image_fit(s, FIG / "student-billing.png", 0.7, 2.38, 5.95, 3.45)
image_fit(s, FIG / "admin-billing.png", 6.75, 2.38, 5.95, 3.45)
chip(s, "Allowance metering", 0.7, 6.05, 1.9)
chip(s, "Invoices", 2.72, 6.05, 1.1)
chip(s, "Revenue by gateway", 3.94, 6.05, 1.9)
chip(s, "Payer drill-down", 5.96, 6.05, 1.6)
footer(s)

# ---------------------------------------------------------------- 14. admin
s = slide()
bg(s, WHITE)
bg_light(s, "mobile-admin-billing.png")
header(s, "Administration and reporting", "A payer drill-down and reports on demand")
text(s, "Administrators review postings and documents, verify users, inspect payers, and generate placement, application, hire, and verification reports for a date range.",
     0.7, 1.65, 5.55, 0.9, 12.5, GRAY, line_spacing=1.1)
text(s, "Selecting “View profile” opens a payer modal immediately and loads only that payer's plan, usage, invoices, and transactions.",
     0.7, 2.62, 5.55, 0.75, 12.5, GRAY, line_spacing=1.1)
text(s, "16 s → 1.4 s", 0.7, 3.55, 5.4, 0.65, 30, RED, True)
text(s, "Warm report latency after replacing per-row queries with grouped joins and eager loading.",
     0.7, 4.2, 5.5, 0.6, 11.5, GRAY, line_spacing=1.05)
chip(s, "Grouped queries", 0.7, 4.95, 1.75)
chip(s, "Payer modal", 2.58, 4.95, 1.3)
chip(s, "CSV export", 4.0, 4.95, 1.2)
image_fit(s, FIG / "admin-reports.png", 6.55, 1.65, 6.05, 4.25)
shadow_card(s, 9.72, 4.22, 2.78, 2.30, RED)
image_fit(s, FIG / "admin-payer-profile.png", 9.80, 4.30, 2.62, 2.14, pad=0.0, backdrop=False)
footer(s)

# ---------------------------------------------------------------- 15. assistant
s = slide()
bg(s, WHITE)
bg_light(s, "student-billing.png")
header(s, "AI career assistant", "A career coach inside the product")
image_fit(s, FIG / "student-chat.png", 0.7, 1.65, 6.35, 4.95)
text(s, "The assistant is grounded in the signed-in student's profile and the live catalogue. It answers questions about eligibility, documents, deadlines, skill gaps, and what to do next, then offers actions that jump straight to the relevant screen.",
     7.3, 1.65, 5.25, 1.55, 12.5, GRAY, line_spacing=1.1)
text(s, "01  Grounded in the record", 7.3, 3.35, 5.2, 0.3, 13, RED, True)
text(s, "Course, CGPA, skills, documents, and live matches.", 7.3, 3.65, 5.2, 0.5, 11.5, DARK)
text(s, "02  Explains the next step", 7.3, 4.22, 5.2, 0.3, 13, RED, True)
text(s, "Eligibility, missing documents, skill gaps, and deadlines.", 7.3, 4.52, 5.2, 0.5, 11.5, DARK)
text(s, "03  Hands off when needed", 7.3, 5.09, 5.2, 0.3, 13, RED, True)
text(s, "Escalates to the placement office with contact details.", 7.3, 5.39, 5.2, 0.5, 11.5, DARK)
chip(s, "Plain language", 7.3, 6.15, 1.35)
chip(s, "Profile-aware", 8.8, 6.15, 1.35)
chip(s, "Human handoff", 10.3, 6.15, 1.4)
footer(s)

# ---------------------------------------------------------------- 16. architecture
s = slide()
bg(s, LIGHT)
bg_light(s, "admin-requirements.png")
header(s, "Architecture", "Domain-driven design with explicit ports and adapters")
text(s, "The client is a single-page Next.js application. The server is a FastAPI application with routers, application services, domain rules, and repository or gateway adapters. PostgreSQL on Neon is the system of record.",
     0.7, 1.65, 11.9, 0.9, 13, GRAY, line_spacing=1.1)


def box(x, y, w, h, title, body, fill=WHITE):
    card(s, x, y, w, h, fill)
    text(s, title, x + 0.16, y + 0.16, w - 0.32, 0.3, 12, RED, True)
    text(s, body, x + 0.16, y + 0.50, w - 0.32, 0.5, 10.5, GRAY, line_spacing=1.02)


box(0.7, 2.75, 2.75, 1.05, "Next.js / React", "Public site and role dashboards")
box(4.2, 2.75, 2.75, 1.05, "FastAPI", "Routers and application services")
box(7.7, 2.75, 2.75, 1.05, "Domain", "Matching, billing, and rules")
box(11.2, 2.75, 1.4, 1.05, "Ports", "Flutterwave, e-mail")
box(4.2, 4.75, 2.75, 1.05, "PostgreSQL on Neon", "SQLAlchemy repositories")
box(7.7, 4.75, 2.75, 1.05, "Test suite", "In-memory fakes, SQLite")
for x in (3.55, 7.05, 10.55):
    rect(s, x, 3.16, 0.55, 0.2, RED, None, shape=MSO_SHAPE.RIGHT_ARROW)
rect(s, 5.45, 3.9, 0.2, 0.75, RED, None, shape=MSO_SHAPE.DOWN_ARROW)
text(s, "The same codebase runs locally with SQLite and a sandbox gateway, so tests are fast and deterministic. Configuration is read from environment variables and secrets are never committed.",
     0.7, 6.15, 11.9, 0.55, 12, GRAY, line_spacing=1.08)
footer(s, 12)

# ---------------------------------------------------------------- 13. matching model
s = slide()
bg(s, WHITE)
bg_light(s, "admin-payer-profile.png")
header(s, "Matching model", "Transparent weights, measurable outcomes")
text(s, "The score is a weighted sum of skill coverage C, course fit Fc, and grade or availability fit Fg.",
     0.7, 1.65, 5.55, 0.6, 12.5, GRAY, line_spacing=1.08)
text(s, "S = 100 (0.60C + 0.25Fc + 0.15Fg)", 0.7, 2.35, 5.6, 0.6, 24, RED, True)
text(s, "For gigs the weights are 80/20, and for entry-level roles they are 50/30/20. The weights live in a MatchingPolicy value object that validates they are non-negative and sum to one.",
     0.7, 3.12, 5.55, 1.1, 12, GRAY, line_spacing=1.08)
text(s, "Confidence weighting", 0.7, 4.38, 5.4, 0.3, 12, RED, True)
text(s, "Beginner 0.50  |  Intermediate 0.75  |  Advanced 1.00  |  Unrated 1.00",
     0.7, 4.7, 5.6, 0.7, 10.5, DARK, line_spacing=1.05)
table(s, [
    ["Opportunity", "Skills", "Course", "Grade / availability"],
    ["Internship", "0.60", "0.25", "0.15 (grade)"],
    ["Gig", "0.80", "—", "0.20 (remote)"],
    ["Entry-level", "0.50", "0.30", "0.20 (grade)"],
], 6.65, 1.72, 5.95, 2.15, widths=[1.8, 1.1, 1.0, 2.05], size=13, header_h=0.45)
text(s, "Every result carries the score, matched skills, missing skills, the three fit flags, and an explanation. The student sees what to improve before the next application.",
     6.65, 4.12, 5.95, 0.9, 12.5, GRAY, line_spacing=1.1)
for i, (value, label) in enumerate([("78%", "match score"), ("6 / 7", "skills matched"),
                                    ("Docker", "next skill to learn")]):
    x = 6.65 + i * 2.02
    card(s, x, 5.15, 1.86, 1.50)
    text(s, value, x + 0.18, 5.32, 1.50, 0.46, 22, RED, True)
    text(s, label, x + 0.18, 5.86, 1.50, 0.55, 10.5, GRAY, line_spacing=1.05)
footer(s, 13)

# ---------------------------------------------------------------- 14. testing
s = slide()
bg(s, LIGHT)
bg_light(s, "employer-overview.png")
header(s, "Testing and evaluation", "Evidence, not just a demonstration")
stat(s, "247", "automated tests cover domain rules, billing, matching, administration, and reports", 0.7, 1.7, 2.7, 1.55)
stat(s, "100%", "passing backend suite; strict TypeScript check and production build are clean", 3.65, 1.7, 2.7, 1.55)
stat(s, "1.4 s", "warm report latency, down from about 16 s on the hosted database", 6.6, 1.7, 2.7, 1.55)
stat(s, "390 px", "mobile width verified for public, student, employer, and admin workflows", 0.7, 3.5, 2.7, 1.55)
text(s, "The evaluation covered functional flows, performance, and the case-study experience. A Free employer upgrades to Pro and the badge, limit, and billing panel update immediately. A duplicate webhook does not create a second transaction. An administrator opens any payer profile from the billing table.",
     3.65, 3.5, 5.65, 1.55, 12, GRAY, line_spacing=1.1)
image_fit(s, FIG / "mobile-admin-reports.png", 9.65, 1.7, 2.95, 5.0)
footer(s, 14)

# ---------------------------------------------------------------- 15. sustainability
s = slide()
bg(s, WHITE)
bg_light(s, "admin-billing.png")
header(s, "Sustainability plan", "How the platform earns revenue and covers its costs")
text(s, "The service earns revenue from organisation subscriptions, Student Plus, university licences, featured listings, analytics add-ons, and grants. At launch, fixed costs are about $571 per month.",
     0.7, 1.65, 5.55, 1.0, 12.5, GRAY, line_spacing=1.1)
table(s, [
    ["Year", "Revenue", "Cost", "Surplus"],
    ["1", "$23,200", "$12,000", "$11,200"],
    ["2", "$85,500", "$38,000", "$47,500"],
    ["3", "$204,000", "$85,000", "$119,000"],
], 0.7, 2.85, 5.3, 2.15, widths=[0.8, 1.6, 1.45, 1.45], size=13, header_h=0.45)
text(s, "Break-even", 6.65, 1.65, 5.4, 0.3, 12, RED, True)
text(s, "≈ 20 Pro subscribers", 6.65, 1.98, 5.5, 0.45, 20, DARK, True)
text(s, "≈ 59 Student Plus subscribers", 6.65, 2.45, 5.5, 0.4, 16, DARK, True)
text(s, "≈ 27 users at a 60/40 mix", 6.65, 2.88, 5.5, 0.4, 16, DARK, True)
text(s, "or one university licence + 6 Pro", 6.65, 3.31, 5.5, 0.4, 16, RED, True)
card(s, 6.65, 4.05, 5.95, 1.35, LIGHT)
text(s, "First sales priority: a university licence. One licence plus six Pro subscribers covers the launch cost, while the free tier remains large enough that no student is excluded from applying.",
     6.85, 4.18, 5.55, 1.1, 11.5, GRAY, line_spacing=1.08)
text(s, "BEYOND SUBSCRIPTIONS", 6.65, 5.72, 5.9, 0.24, 10, RED, True)
chip(s, "University licence", 6.65, 6.03, 1.85)
chip(s, "Featured listing", 8.62, 6.03, 1.55)
chip(s, "Analytics add-on", 10.29, 6.03, 1.75)
footer(s, 15)

# ---------------------------------------------------------------- 16. roadmap and maintenance
s = slide()
bg(s, DARK)
bg_photo(s, BG_ROADMAP)
text(s, "WHAT COMES NEXT", 0.7, 0.35, 11.8, 0.28, 11, RED, True)
text(s, "Feature roadmap and maintenance plan", 0.7, 0.62, 11.9, 0.72, 27, WHITE, True)
rect(s, 0.7, 1.36, 1.05, 0.055, RED)
text(s, "Four product increments sit behind the explanation contract; one operating routine keeps billing, matching, and permissions trustworthy.",
     0.7, 1.52, 11.9, 0.4, 12, RGBColor(0xC7, 0xCD, 0xD6), line_spacing=1.05)

CARD = RGBColor(0x0F, 0x17, 0x25)
EDGE = RGBColor(0x2C, 0x35, 0x45)
MUTED = RGBColor(0xB8, 0xC0, 0xCC)
card(s, 0.7, 2.02, 6.15, 4.88, CARD, EDGE)
card(s, 7.0, 2.02, 5.63, 4.88, CARD, EDGE)
text(s, "FEATURE PLAN", 0.98, 2.2, 5.6, 0.24, 10, RED, True)
text(s, "MAINTENANCE PLAN", 7.28, 2.2, 5.1, 0.24, 10, RED, True)

features = [
    ("NOW", "Accessibility audit",
     "WCAG 2.1 AA review and fixes across the public, student, and employer flows."),
    ("NEXT", "Semantic matching",
     "Embeddings and learning-to-rank behind the same explanation contract."),
    ("NEXT", "Offline-first PWA",
     "Installable client with a cached catalogue for low-bandwidth users."),
    ("LATER", "Localisation",
     "Luganda and Runyankole interfaces, starting with the student journey."),
]
for i, (phase, title, body) in enumerate(features):
    y = 2.62 + i * 1.03
    rect(s, 0.98, y + 0.03, 0.07, 0.78, RED)
    text(s, phase, 1.2, y, 0.9, 0.2, 8.5, RED, True)
    text(s, title, 1.2, y + 0.2, 3.2, 0.3, 13.5, WHITE, True)
    text(s, body, 1.2, y + 0.5, 5.35, 0.5, 10.5, MUTED, line_spacing=1.03)

maintenance = [
    ("Monitoring", "Health checks every minute from two regions; structured logs kept for 30 days."),
    ("Backups", "Point-in-time recovery plus weekly encrypted dumps; RPO 24 h, RTO 4 h."),
    ("Updates", "Dependencies monthly, advisories weekly, regression tests on every release."),
    ("Support", "E-mail and WhatsApp; Pro answered in one business day, Enterprise in four hours."),
    ("Release gate", "Tests and the strict type check pass before any build is promoted."),
]
for i, (title, body) in enumerate(maintenance):
    y = 2.62 + i * 0.84
    text(s, title, 7.28, y, 4.9, 0.26, 11.5, WHITE, True)
    text(s, body, 7.28, y + 0.27, 5.05, 0.45, 9.8, MUTED, line_spacing=1.02)

footer_dark(s)

# ---------------------------------------------------------------- 17. conclusion
s = slide()
bg(s, DARK)
bg_photo(s, BG_CONCLUSION)
text(s, "WHAT WE DELIVERED", 0.8, 0.7, 6.0, 0.3, 11, RED, True)
text(s, "A working platform,\nnot just a prototype.", 0.8, 1.05, 6.3, 1.05, 34, WHITE, True, line_spacing=0.95)
text(s, "BrighterWorks shows that one shared domain and billing model can serve two distinct portals without collapsing their workflows. Explainable matching is practical at this scale, billing can be server-authoritative and auditable, and administrative reporting can be fast enough for daily use.",
     0.8, 2.45, 5.8, 1.6, 13, RGBColor(0xD1, 0xD5, 0xDB), line_spacing=1.12)
text(s, "Next steps", 0.8, 4.35, 5.8, 0.3, 12, RED, True)
bullets(s, [
    "Pilot with the Makerere placement office and measure time saved per cycle.",
    "Run a priced employer pilot to test willingness to pay.",
    "Add Ugandan-language and low-bandwidth modes.",
    "Explore a university licence as the first sustainable revenue channel.",
], 0.8, 4.7, 5.9, 1.8, size=11.5, color=WHITE, space=5)
collage(s, 7.15, 0, 6.18, 7.5, main="home.png", lower="placements.png", phone="mobile-home.png")
rect(s, 7.15, 0, 0.08, 7.5, RED)
text(s, f"{PAGE[0]}", 0.8, 6.75, 1.0, 0.3, 11, RGBColor(0x6B, 0x72, 0x80))
text(s, "BrighterWorks  |  Group 8, 24, 25", 1.5, 6.75, 5.0, 0.3, 11, RGBColor(0x6B, 0x72, 0x80))

# ---------------------------------------------------------------- 18. thank you
s = slide()
bg(s, DARK)
bg_photo(s, BG_THANKS)
rect(s, 0.8, 1.55, 0.08, 4.2, RED)
text(s, "Thank you", 1.15, 1.5, 8.0, 0.9, 48, WHITE, True)
text(s, "A clearer path from learning to work.", 1.15, 2.55, 8.0, 0.55, 22, RGBColor(0xD1, 0xD5, 0xDB))
text(s, "Group 8, 24, and 25", 1.15, 3.55, 7.0, 0.35, 14, WHITE, True)
text(s, "Department of Computer Science, Makerere University", 1.15, 3.95, 7.0, 0.35, 12, RGBColor(0x9C, 0xA3, 0xAF))
text(s, "COE 2105: Entrepreneurship  |  Lecturer: Dr. Margaret Nagwovuma", 1.15, 4.3, 7.5, 0.35, 12, RGBColor(0x9C, 0xA3, 0xAF))
text(s, "Backend: global-inetrnship.onrender.com", 1.15, 5.3, 7.0, 0.3, 12, RGBColor(0xD1, 0xD5, 0xDB),
     link="https://global-inetrnship.onrender.com", link_color=RGBColor(0x93, 0xC5, 0xFD))
text(s, "Docs: global-inetrnship.onrender.com/docs", 1.15, 5.68, 7.0, 0.3, 12, RGBColor(0xD1, 0xD5, 0xDB),
     link="https://global-inetrnship.onrender.com/docs", link_color=RGBColor(0x93, 0xC5, 0xFD))
text(s, "Source: github.com/RWANGOGA/Global-inetrnship", 1.15, 6.06, 7.0, 0.3, 12, RGBColor(0xD1, 0xD5, 0xDB),
     link="https://github.com/RWANGOGA/Global-inetrnship", link_color=RGBColor(0x93, 0xC5, 0xFD))
shadow_card(s, 9.55, 1.35, 3.45, 2.85)
image_fit(s, FIG / "home.png", 9.63, 1.43, 3.29, 2.69, pad=0.02, backdrop=False)
shadow_card(s, 11.05, 4.55, 1.95, 2.55)
image_fit(s, FIG / "mobile-home.png", 11.12, 4.62, 1.81, 2.41, pad=0.0, backdrop=False)
rect(s, 9.15, 0, 0.08, 7.5, RED)

prs.save(OUT)


def recolor_hyperlink_theme(path, color="93C5FD"):
    """PowerPoint paints hyperlink runs with the theme colour, so retint the
    theme's link colour to stay legible on the dark closing slide."""
    import re
    import shutil
    import zipfile

    tmp = path.with_suffix(".tmp.pptx")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "ppt/theme/theme1.xml":
                xml = data.decode("utf-8")
                xml = re.sub(r'(<a:hlink><a:srgbClr val=")[0-9A-Fa-f]{6}("/>)',
                             rf"\g<1>{color}\g<2>", xml)
                xml = re.sub(r'(<a:folHlink><a:srgbClr val=")[0-9A-Fa-f]{6}("/>)',
                             rf"\g<1>{color}\g<2>", xml)
                data = xml.encode("utf-8")
            dst.writestr(item, data)
    shutil.move(tmp, path)


recolor_hyperlink_theme(OUT)
print(f"wrote {OUT} ({len(prs.slides)} slides)")
