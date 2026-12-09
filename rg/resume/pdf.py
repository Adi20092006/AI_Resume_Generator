"""
ATS-friendly PDF writer (ReportLab canvas).

* One column, real selectable text, standard headings, "•" bullets.
* Template-driven (see templates.py): fonts, sizes, colours, alignment, order.
* Headings and entry titles are never stranded at the bottom of a page: each
  heading is kept with its first entry, each title with its first bullet.
* Dates are drawn after the entry text so text extraction reads in order.
"""
import io
import os
import re
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from .docmodel import SECTION_LABELS, clean, normalize
from .templates import get_theme

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE_W, PAGE_H = A4

# ------------------------------------------------------------------ fonts
FONT_DIRS = [
    os.path.join(BASE_DIR, "fonts"), "C:/Windows/Fonts", "/Library/Fonts",
    "/System/Library/Fonts/Supplemental", os.path.expanduser("~/Library/Fonts"),
    "/usr/share/fonts", os.path.expanduser("~/.fonts"),
]
FAMILIES = {
    "sans": [
        ("Calibri", "calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
        ("Carlito", "Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf", "Carlito-BoldItalic.ttf"),
        ("Arial", "arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
        ("LiberationSans", "LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf",
         "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    ],
    "serif": [
        ("TimesNewRoman", "times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
        ("LiberationSerif", "LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf",
         "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"),
    ],
}
BUILTIN = {"sans": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique"),
           "serif": ("Times-Roman", "Times-Bold", "Times-Italic")}
_index, _fonts = None, {}


def _font_index():
    global _index
    if _index is None:
        _index = {}
        for folder in FONT_DIRS:
            if os.path.isdir(folder):
                for root, _, files in os.walk(folder):
                    for f in files:
                        if f.lower().endswith(".ttf"):
                            _index.setdefault(f.lower(), os.path.join(root, f))
    return _index


def get_fonts(kind):
    """(regular, bold, italic, is_ttf) for 'sans' or 'serif'. Cached."""
    if kind in _fonts:
        return _fonts[kind]
    idx = _font_index()
    for fam, reg, bold, ital, bital in FAMILIES[kind]:
        paths = [idx.get(f.lower()) for f in (reg, bold, ital, bital)]
        if not (paths[0] and paths[1]):
            continue
        try:
            names = [fam, fam + "-Bold", fam + "-Italic", fam + "-BoldItalic"]
            for n, p in zip(names, paths):
                pdfmetrics.registerFont(TTFont(n, p or paths[0]))
            pdfmetrics.registerFontFamily(fam, normal=names[0], bold=names[1],
                                          italic=names[2], boldItalic=names[3])
            _fonts[kind] = (names[0], names[1], names[2], True)
            return _fonts[kind]
        except Exception:
            continue
    _fonts[kind] = BUILTIN[kind] + (False,)
    return _fonts[kind]


# ------------------------------------------------------------------ text
NUMBER_PATTERN = r"\d+(?:\.\d+)?\s?%|\d+(?:\.\d+)?\s?/\s?(?:10|4)(?!\d)"


class Text:
    """Escapes text safely for ReportLab and for the active font."""

    def __init__(self, is_ttf):
        self.is_ttf = is_ttf

    def esc(self, value):
        t = clean(value)
        if not self.is_ttf:  # built-in fonts only cover Latin-1/cp1252
            t = t.encode("cp1252", "replace").decode("cp1252")
        return xml_escape(t)

    def highlight(self, value, keywords, bold_skills=True):
        safe = self.esc(value)
        pats = []
        if keywords and bold_skills:
            kw = sorted((xml_escape(k) for k in keywords), key=len, reverse=True)
            pats.append(r"(?<![\w+#])(?:" + "|".join(re.escape(k) for k in kw) + r")(?![\w+#])")
        pats.append(NUMBER_PATTERN)
        rx = re.compile("|".join(pats), re.I)
        return rx.sub(lambda m: f"<b>{m.group(0)}</b>", safe)


def skill_keywords(skills):
    words = set()
    for g in skills:
        for it in g["items"]:
            words.add(it)
            base = re.sub(r"\s*\(.*?\)", "", it).strip()
            if len(base) >= 2:
                words.add(base)
    return {w for w in words if len(w) >= 2}


# ------------------------------------------------------------------ elements
def build_elements(resume, theme, T):
    """Resume -> flat list of drawing elements (kind, ...)."""
    E, kw = [], skill_keywords(resume["skills"])
    bs = theme["bold_skills"]
    c = resume["contact"]

    E.append(("name", c["name"] or "Your Name"))
    parts = []
    for kind, val in (("email", c["email"]), ("text", c["phone"]), ("text", c["location"]),
                      ("url", c["linkedin"]), ("url", c["github"])):
        if not val:
            continue
        t = T.esc(val)
        if kind == "email":
            t = f'<link href="mailto:{xml_escape(val)}">{t}</link>'
        elif kind == "url":
            href = val if val.lower().startswith("http") else "https://" + val
            t = f'<link href="{xml_escape(href)}">{t}</link>'
        parts.append(t)
    if parts:
        E.append(("contact", "  |  ".join(parts)))
    if theme["header_rule"]:
        E.append(("rule",))

    def head(key):
        label = SECTION_LABELS[key]
        E.append(("heading", label.upper() if theme["heading_case"] == "upper" else label))

    gap = theme["entry_gap"]
    for key in theme["order"]:
        if key == "summary" and resume["summary"]:
            head(key)
            E.append(("text", T.highlight(resume["summary"], kw, bs)))
        elif key == "skills" and resume["skills"]:
            head(key)
            for g in resume["skills"]:
                items = T.esc(", ".join(g["items"]))
                label = f"<b>{T.esc(g['category'])}:</b> " if g["category"] else ""
                E.append(("text", label + items))
        elif key == "education" and resume["education"]:
            head(key)
            for e in resume["education"]:
                left = f"<b>{T.esc(e['degree'])}</b>" if e["degree"] else ""
                if e["institution"]:
                    left += (", " if e["degree"] else "") + T.esc(e["institution"])
                E.append(("title", left, e["duration"]))
                if e["score"]:
                    E.append(("sub", T.highlight(e["score"], None)))
                E.append(("space", gap))
        elif key == "experience" and resume["experience"]:
            head(key)
            for e in resume["experience"]:
                left = f"<b>{T.esc(e['role'])}</b>" if e["role"] else ""
                if e["organization"]:
                    left += (" | " if e["role"] else "") + T.esc(e["organization"])
                E.append(("title", left, e["duration"]))
                for p in e["points"]:
                    E.append(("bullet", T.highlight(p, kw, bs)))
                E.append(("space", gap))
        elif key == "projects" and resume["projects"]:
            head(key)
            for e in resume["projects"]:
                left = f"<b>{T.esc(e['name'])}</b>"
                if e["technologies"]:
                    left += f" | <i>{T.esc(e['technologies'])}</i>"
                E.append(("title", left, ""))
                for p in e["points"]:
                    E.append(("bullet", T.highlight(p, kw, bs)))
                E.append(("space", gap))
        elif key == "certifications" and resume["certifications"]:
            head(key)
            for e in resume["certifications"]:
                m = f"<b>{T.esc(e['name'])}</b>"
                if e["issuer"]:
                    m += f" \u2013 {T.esc(e['issuer'])}"
                if e["year"]:
                    m += f" ({T.esc(e['year'])})"
                E.append(("bullet", m))
        elif key == "achievements" and resume["achievements"]:
            head(key)
            for a in resume["achievements"]:
                E.append(("bullet", T.highlight(a, kw, bs)))
        elif key == "languages" and resume["languages"]:
            head(key)
            E.append(("text", T.esc(", ".join(resume["languages"]))))
    return E


# ------------------------------------------------------------------ writer
KEEP_WITH_NEXT = {"name", "contact", "heading", "title", "sub"}


class Writer:
    def __init__(self, buffer, theme, fonts, title, author):
        self.th = theme
        self.reg, self.bold, self.ital, _ = fonts
        self.c = canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
        self.c.setTitle(title)
        self.c.setAuthor(author)
        self.c.setSubject("Resume")
        self.c.setCreator("AI Resume Builder")
        self.x0 = theme["margin_x"]
        self.w = PAGE_W - 2 * self.x0
        self.top = PAGE_H - theme["margin_top"]
        self.bottom = theme["margin_bottom"]
        self.y = self.top
        col = lambda k: colors.HexColor(theme[k])
        self.accent, self.ink, self.muted = col("accent"), col("text"), col("muted")
        bs, ls = theme["body_size"], theme["leading"]
        center = TA_CENTER if theme["contact_align"] == "center" else TA_LEFT
        self.styles = {
            "body": ParagraphStyle("body", fontName=self.reg, fontSize=bs, leading=ls,
                                   textColor=self.ink, alignment=TA_LEFT),
            "bullet": ParagraphStyle("bullet", fontName=self.reg, fontSize=bs, leading=ls,
                                     textColor=self.ink, leftIndent=14, bulletIndent=3,
                                     bulletFontName=self.reg, bulletFontSize=bs, spaceAfter=1.5),
            "title": ParagraphStyle("title", fontName=self.reg, fontSize=bs + 0.5,
                                    leading=ls + 0.3, textColor=self.ink),
            "sub": ParagraphStyle("sub", fontName=self.ital, fontSize=bs - 0.5,
                                  leading=ls - 0.7, textColor=self.muted),
            "contact": ParagraphStyle("contact", fontName=self.reg, fontSize=bs,
                                      leading=ls, textColor=self.muted, alignment=center),
        }

    # each _make_* returns (height, draw(y_top))
    def _make(self, el):
        kind = el[0]
        if kind == "name":
            size = self.th["name_size"]
            while pdfmetrics.stringWidth(el[1], self.bold, size) > self.w and size > 14:
                size -= 0.5
            def draw(y, text=el[1], size=size):
                self.c.setFillColor(self.accent)
                self.c.setFont(self.bold, size)
                if self.th["name_align"] == "center":
                    self.c.drawCentredString(PAGE_W / 2, y - size, text)
                else:
                    self.c.drawString(self.x0, y - size, text)
            return size * 1.15 + 6, draw
        if kind == "rule":
            def draw(y):
                self.c.setStrokeColor(self.accent)
                self.c.setLineWidth(1.4)
                self.c.line(self.x0, y - 2, PAGE_W - self.x0, y - 2)
            return 6, draw
        if kind == "heading":
            hs, before = self.th["head_size"], self.th["section_gap"]
            def draw(y, text=el[1]):
                self.c.setFillColor(self.accent)
                self.c.setFont(self.bold, hs)
                self.c.drawString(self.x0, y - before - hs, text)
                if self.th["heading_rule"]:
                    self.c.setStrokeColor(self.accent)
                    self.c.setLineWidth(0.7)
                    self.c.line(self.x0, y - before - hs - 3.5, PAGE_W - self.x0, y - before - hs - 3.5)
            return before + hs + (9 if self.th["heading_rule"] else 6), draw
        if kind == "title":
            right = clean(el[2])
            rw = pdfmetrics.stringWidth(right, self.bold, self.th["body_size"]) + 12 if right else 0
            para = Paragraph(el[1], self.styles["title"])
            _, h = para.wrap(self.w - rw, 0)
            def draw(y, para=para, h=h, right=right):
                para.drawOn(self.c, self.x0, y - h)          # entry text first...
                if right:                                      # ...then the date
                    self.c.setFillColor(self.ink)
                    self.c.setFont(self.bold, self.th["body_size"])
                    self.c.drawRightString(PAGE_W - self.x0, y - self.th["body_size"] - 0.5, right)
            return h + 1.5, draw
        if kind == "space":
            return el[1], (lambda y: None)
        style = {"text": "body", "bullet": "bullet", "sub": "sub", "contact": "contact"}[kind]
        para = (Paragraph(el[1], self.styles[style], bulletText="\u2022") if kind == "bullet"
                else Paragraph(el[1], self.styles[style]))
        _, h = para.wrap(self.w, 0)
        extra = 5 if kind == "contact" else 2 if kind in ("text", "sub") else 0
        return h + extra, (lambda y, para=para, h=h: para.drawOn(self.c, self.x0, y - h))

    def render(self, elements):
        items = [(el[0],) + self._make(el) for el in elements]
        for i, (kind, h, draw) in enumerate(items):
            need, j = h, i
            while items[j][0] in KEEP_WITH_NEXT and j + 1 < len(items):
                j += 1
                need += items[j][1]
            if self.y - need < self.bottom and self.y < self.top - 1:
                self.c.showPage()
                self.y = self.top
                if kind == "space":
                    continue
            draw(self.y)
            self.y -= h
        self.c.showPage()
        self.c.save()


def create_pdf(doc, template_key="classic"):
    """Flat doc (or normalized resume) -> BytesIO holding the PDF."""
    resume = doc if "contact" in doc else normalize(doc)
    theme = get_theme(template_key)
    fonts = get_fonts(theme["font"])
    T = Text(fonts[3])
    name = clean(resume["contact"]["name"]) or "Resume"
    buf = io.BytesIO()
    Writer(buf, theme, fonts, f"{name} - Resume", name).render(build_elements(resume, theme, T))
    buf.seek(0)
    return buf
