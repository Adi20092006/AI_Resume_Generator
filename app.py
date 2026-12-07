"""
AI Resume Generator  (Flask + Ollama llama3.2 + ReportLab canvas)

PDF design goals
----------------
* ATS friendly : single column, real selectable text, standard section
                 headings, simple "•" bullets, no tables / images / icons.
* Centered header : Name, then Email | Phone (and optional extras) centered.
* Font : Calibri if available, else Carlito (Calibri-compatible), else Arial,
         else Liberation Sans (Arial-compatible), else built-in Helvetica
         (Arial's PDF equivalent).  Drop calibri.ttf / calibrib.ttf / calibrii.ttf
         into a "fonts" folder next to this file to force Calibri on any OS.
* Highlighting : bold job titles / degrees / project names, bold skill
                 categories, and automatic bold for the user's skills and
                 numbers (percentages, CGPA) wherever they appear in the text.
"""

import io
import json
import os
import re
from xml.sax.saxutils import escape as xml_escape

import requests
from flask import Flask, request, jsonify, send_file, render_template

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

app = Flask(__name__)

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.2"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------------
# 1.  PROMPT  (short + structured: works much better with a 3B model)
# ----------------------------------------------------------------------
PROMPT_TEMPLATE = """You are an expert resume writer and ATS optimization specialist.
Turn the USER INFORMATION below into polished, ATS-friendly resume content.

STRICT RULES
- Use ONLY facts present in the USER INFORMATION. Never invent skills,
  experience, certifications, dates, marks, metrics or results.
- Keep names, institutions, degrees, years, marks and percentages EXACTLY as given.
- Never write placeholders such as "N/A" or "Not Available".
- If there is no data for a section, return an empty list [] for it.
- Rewrite casual wording into formal, professional English. Do not copy raw text.
- Use industry-standard names for technologies (e.g. "JavaScript", "MySQL", "Python").
- Do not turn academic or personal projects into work experience.
- Do not treat courses, skills or projects as certifications.
- Bullet points ("points") must be short (max 25 words), start with a strong
  action verb (Developed, Built, Designed, Implemented, Integrated...),
  and mention the technology used. No first-person words (I, my).

SECTION RULES
- "summary": exactly 40-50 words. Based mainly on education, then skills and projects.
  If the person is a fresher, do not claim professional experience.
- "objective": 1-2 sentences about learning, applying technical skills and
  contributing to an organization. No exaggeration.
- "skills": group into categories, e.g. "Programming Languages", "Web Technologies",
  "Databases", "Tools & Platforms", "Core Concepts", "Soft Skills".
  Only include skills supported by the data. No duplicates.
- "projects": give 2-3 points each, explaining purpose, technologies and key
  functionality that the data supports. Do not invent features.

OUTPUT: return ONLY one valid JSON object (no markdown, no comments) in exactly this shape:

{
  "summary": "string",
  "objective": "string",
  "skills": [
    {"category": "Programming Languages", "items": ["Python", "Java"]}
  ],
  "education": [
    {"degree": "string", "institution": "string", "duration": "string", "score": "string"}
  ],
  "experience": [
    {"role": "string", "organization": "string", "duration": "string", "points": ["string"]}
  ],
  "projects": [
    {"name": "string", "technologies": ["string"], "points": ["string"]}
  ],
  "certifications": [
    {"name": "string", "issuer": "string", "year": "string"}
  ]
}

Use "" for a missing field inside an object (for example no score given).

USER INFORMATION:
__USER_DATA__
"""


def generate_resume_content(user_data):
    prompt = PROMPT_TEMPLATE.replace(
        "__USER_DATA__", json.dumps(user_data, indent=2, ensure_ascii=False)
    )

    last_error = None
    for _ in range(2):  # one retry if the model returns broken JSON
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.3, "num_ctx": 4096},
            },
            timeout=180,
        )
        response.raise_for_status()
        raw = response.json().get("response", "")
        try:
            data = json.loads(_strip_fences(raw))
            if isinstance(data, dict):
                return data
            last_error = ValueError("Model did not return a JSON object")
        except json.JSONDecodeError as exc:
            last_error = exc
    raise ValueError(f"Invalid JSON from model: {last_error}")


def _strip_fences(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return text


# ----------------------------------------------------------------------
# 2.  FONTS  (Calibri / Arial, with graceful fallbacks)
# ----------------------------------------------------------------------
FONT_DIRS = [
    os.path.join(BASE_DIR, "fonts"),
    "C:/Windows/Fonts",
    "/Library/Fonts",
    "/System/Library/Fonts/Supplemental",
    os.path.expanduser("~/Library/Fonts"),
    "/usr/share/fonts",
    os.path.expanduser("~/.fonts"),
]

# (family name, regular, bold, italic, bold-italic)
FONT_CANDIDATES = [
    ("Calibri", "calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    ("Carlito", "Carlito-Regular.ttf", "Carlito-Bold.ttf",
     "Carlito-Italic.ttf", "Carlito-BoldItalic.ttf"),
    ("Arial", "arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    ("LiberationSans", "LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf",
     "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
]

_font_index = None


def _index_fonts():
    """Build {lowercase filename: full path} once."""
    global _font_index
    if _font_index is None:
        _font_index = {}
        for folder in FONT_DIRS:
            if not os.path.isdir(folder):
                continue
            for root, _, files in os.walk(folder):
                for name in files:
                    if name.lower().endswith(".ttf"):
                        _font_index.setdefault(name.lower(), os.path.join(root, name))
    return _font_index


def register_fonts():
    """Returns (regular, bold, italic) font names that are safe to use."""
    index = _index_fonts()
    for family, reg, bold, ital, bital in FONT_CANDIDATES:
        paths = [index.get(f.lower()) for f in (reg, bold, ital, bital)]
        if not (paths[0] and paths[1]):
            continue
        try:
            names = [family, family + "-Bold", family + "-Italic", family + "-BoldItalic"]
            for name, path in zip(names, paths):
                pdfmetrics.registerFont(TTFont(name, path or paths[0]))
            pdfmetrics.registerFontFamily(
                family, normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3]
            )
            return names[0], names[1], names[2]
        except Exception:
            app.logger.warning("Could not load font family %s", family)
    # Helvetica is the standard PDF equivalent of Arial.
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


FONT_REGULAR, FONT_BOLD, FONT_ITALIC = register_fonts()


# ----------------------------------------------------------------------
# 3.  TEXT HELPERS
# ----------------------------------------------------------------------
PLACEHOLDERS = {"n/a", "na", "none", "null", "not available", "to be updated", "-", ""}


def clean(value):
    """Return a stripped string, or '' for empty / placeholder values."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(clean(v) for v in value if clean(v))
    text = str(value).strip()
    return "" if text.lower() in PLACEHOLDERS else text


def as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [v for v in value if v not in (None, "", [], {})]
    if isinstance(value, str):
        return [value] if clean(value) else []
    return [value]


def pick(item, *keys):
    """First non-empty value among several possible key names."""
    for key in keys:
        if key in item and clean(item[key]):
            return item[key]
    return ""


def esc(text):
    return xml_escape(clean(text))


def lead_split(text, separators):
    """'Title - details' -> ('Title', 'details') using the first separator found."""
    best = None
    for sep in separators:
        pos = text.find(sep)
        if pos > 0 and (best is None or pos < best[0]):
            best = (pos, sep)
    if best:
        return text[:best[0]].strip(), text[best[0] + len(best[1]):].strip()
    return text.strip(), ""


def collect_keywords(skills):
    """Flatten every skill name so it can be bolded wherever it appears."""
    words = set()
    for entry in as_list(skills):
        if isinstance(entry, dict):
            raw = as_list(pick(entry, "items", "skills"))
        else:
            text = clean(entry)
            raw = [text.split(":", 1)[1] if ":" in text else text]
        for chunk in raw:
            for part in re.split(r"[,;|]", clean(chunk)):
                part = part.strip()
                if len(part) >= 2:
                    words.add(part)
                    base = re.sub(r"\s*\(.*?\)", "", part).strip()  # "Python (Pandas)" -> "Python"
                    if len(base) >= 2:
                        words.add(base)
    return words


NUMBER_PATTERN = r"\d+(?:\.\d+)?\s?%|\d+(?:\.\d+)?\s?/\s?(?:10|4)(?!\d)"


def highlight(text, keywords):
    """Escape text, then bold skills and numbers (percentages, CGPA)."""
    safe = esc(text)
    patterns = []
    if keywords:
        kw = sorted((xml_escape(k) for k in keywords), key=len, reverse=True)
        patterns.append(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in kw) + r")(?!\w)")
    patterns.append(NUMBER_PATTERN)
    combined = re.compile("|".join(patterns), re.IGNORECASE)
    return combined.sub(lambda m: f"<b>{m.group(0)}</b>", safe)


# ----------------------------------------------------------------------
# 4.  PDF WRITER  (reportlab.pdfgen.canvas)
# ----------------------------------------------------------------------
NAVY = colors.HexColor("#1F3864")
DARK = colors.HexColor("#1A1A1A")
GREY = colors.HexColor("#444444")

PAGE_W, PAGE_H = A4
MARGIN_X = 44
MARGIN_TOP = 40
MARGIN_BOTTOM = 40
CONTENT_W = PAGE_W - 2 * MARGIN_X

STYLES = {
    "body": ParagraphStyle(
        "body", fontName=FONT_REGULAR, fontSize=10, leading=13.2,
        textColor=DARK, alignment=TA_JUSTIFY),
    "bullet": ParagraphStyle(
        "bullet", fontName=FONT_REGULAR, fontSize=10, leading=13.2,
        textColor=DARK, leftIndent=14, bulletIndent=3, bulletFontName=FONT_REGULAR,
        bulletFontSize=10, spaceAfter=1.5),
    "title": ParagraphStyle(
        "title", fontName=FONT_REGULAR, fontSize=10.5, leading=13.5, textColor=DARK),
    "sub": ParagraphStyle(
        "sub", fontName=FONT_ITALIC, fontSize=9.5, leading=12.5, textColor=GREY),
    "contact": ParagraphStyle(
        "contact", fontName=FONT_REGULAR, fontSize=10, leading=13,
        textColor=GREY, alignment=TA_CENTER),
}


class ResumeWriter:
    def __init__(self, buffer, title, author):
        self.c = canvas.Canvas(buffer, pagesize=A4)
        self.c.setTitle(title)
        self.c.setAuthor(author)
        self.c.setSubject("Resume")
        self.y = PAGE_H - MARGIN_TOP

    # -- layout helpers ------------------------------------------------
    def _ensure(self, height):
        if self.y - height < MARGIN_BOTTOM:
            self.c.showPage()
            self.y = PAGE_H - MARGIN_TOP

    def _paragraph(self, markup, style, indent=0, width=None, bullet=None, gap=0):
        para = Paragraph(markup, style, bulletText=bullet) if bullet else Paragraph(markup, style)
        w = width if width is not None else CONTENT_W - indent
        _, h = para.wrap(w, 0)
        self._ensure(h)
        para.drawOn(self.c, MARGIN_X + indent, self.y - h)
        self.y -= h + gap
        return h

    # -- header --------------------------------------------------------
    def header(self, name, contact_parts):
        c = self.c
        c.setFillColor(NAVY)
        c.setFont(FONT_BOLD, 26)
        c.drawCentredString(PAGE_W / 2, self.y - 24, clean(name))
        self.y -= 34

        links = []
        for kind, value in contact_parts:
            text = esc(value)
            if kind == "email":
                text = f'<link href="mailto:{xml_escape(clean(value))}">{text}</link>'
            elif kind == "url":
                href = clean(value)
                if not href.lower().startswith("http"):
                    href = "https://" + href
                text = f'<link href="{xml_escape(href)}">{text}</link>'
            links.append(text)
        if links:
            self._paragraph("  |  ".join(links), STYLES["contact"], gap=6)

        c.setStrokeColor(NAVY)
        c.setLineWidth(1.6)
        c.line(MARGIN_X, self.y, PAGE_W - MARGIN_X, self.y)
        self.y -= 6

    # -- sections ------------------------------------------------------
    def section(self, heading):
        self._ensure(48)  # keep heading together with at least a first line
        self.y -= 9
        c = self.c
        c.setFillColor(NAVY)
        c.setFont(FONT_BOLD, 11.5)
        c.drawString(MARGIN_X, self.y - 11, heading.upper())
        self.y -= 15
        c.setStrokeColor(NAVY)
        c.setLineWidth(0.7)
        c.line(MARGIN_X, self.y, PAGE_W - MARGIN_X, self.y)
        self.y -= 6

    def text(self, markup, gap=2):
        self._paragraph(markup, STYLES["body"], gap=gap)

    def bullet(self, markup):
        self._paragraph(markup, STYLES["bullet"], bullet="\u2022")

    def title_row(self, left_markup, right_text="", gap=1.5):
        """Bold title on the left, date / score right-aligned on the same line."""
        right_text = clean(right_text)
        right_w = pdfmetrics.stringWidth(right_text, FONT_BOLD, 10) + 10 if right_text else 0
        para = Paragraph(left_markup, STYLES["title"])
        _, h = para.wrap(CONTENT_W - right_w, 0)
        self._ensure(h + 14)  # avoid orphaned titles at page bottom
        para.drawOn(self.c, MARGIN_X, self.y - h)
        if right_text:
            self.c.setFillColor(DARK)
            self.c.setFont(FONT_BOLD, 10)
            self.c.drawRightString(PAGE_W - MARGIN_X, self.y - 10.5, right_text)
        self.y -= h + gap

    def subline(self, markup, gap=2):
        if markup:
            self._paragraph(markup, STYLES["sub"], gap=gap)

    def space(self, pts):
        self.y -= pts

    def finish(self):
        self.c.showPage()
        self.c.save()


# ----------------------------------------------------------------------
# 5.  RESUME RENDERING
# ----------------------------------------------------------------------
def render_skills(w, skills):
    lines = []
    plain = []
    for entry in as_list(skills):
        if isinstance(entry, dict):
            category = clean(pick(entry, "category", "name", "title"))
            items = clean(pick(entry, "items", "skills"))
            if items:
                lines.append((category, items))
        else:
            text = clean(entry)
            if not text:
                continue
            if ":" in text:
                label, items = text.split(":", 1)
                lines.append((label.strip(), items.strip()))
            else:
                plain.append(text)
    if plain:
        lines.append(("" if lines else "Skills", ", ".join(plain)))
    if not lines:
        return False
    w.section("Technical Skills")
    for label, items in lines:
        prefix = f"<b>{esc(label)}:</b> " if label else ""
        w.text(prefix + esc(items), gap=2.5)
    return True


def render_education(w, education, kw):
    items = as_list(education)
    if not items:
        return False
    w.section("Education")
    for item in items:
        if isinstance(item, dict):
            degree = clean(pick(item, "degree", "qualification", "course"))
            school = clean(pick(item, "institution", "school", "college", "university"))
            period = clean(pick(item, "duration", "year", "years", "period"))
            score = clean(pick(item, "score", "marks", "grade", "cgpa", "percentage"))
            if not (degree or school):
                continue
            left = f"<b>{esc(degree)}</b>" if degree else ""
            if school:
                left += (", " if degree else "") + esc(school)
            w.title_row(left, period)
            if score:
                w.subline(f"<b>{esc(score)}</b>" if re.search(r"\d", score) else esc(score))
            w.space(4)
        else:
            text = clean(item)
            if not text:
                continue
            lead, rest = lead_split(text, [" | ", " \u2013 ", " - ", ", "])
            markup = f"<b>{esc(lead)}</b>" + (", " + highlight(rest, None) if rest else "")
            w.text(markup, gap=3)
    return True


def render_experience(w, experience, kw):
    items = as_list(experience)
    if not items:
        return False
    w.section("Experience")
    for item in items:
        if isinstance(item, dict):
            role = clean(pick(item, "role", "title", "position"))
            org = clean(pick(item, "organization", "company", "employer"))
            period = clean(pick(item, "duration", "period", "dates", "year"))
            if not (role or org):
                continue
            left = f"<b>{esc(role)}</b>" if role else ""
            if org:
                left += (" | " if role else "") + esc(org)
            w.title_row(left, period)
            for point in as_list(pick(item, "points", "responsibilities", "description", "details")):
                if clean(point):
                    w.bullet(highlight(point, kw))
            w.space(4)
        else:
            text = clean(item)
            if text:
                w.bullet(highlight(text, kw))
    return True


def render_projects(w, projects, kw):
    items = as_list(projects)
    if not items:
        return False
    w.section("Projects")
    for item in items:
        if isinstance(item, dict):
            name = clean(pick(item, "name", "title", "project"))
            tech = clean(pick(item, "technologies", "tech", "tools", "stack"))
            if not name:
                continue
            left = f"<b>{esc(name)}</b>"
            if tech:
                left += f" | <i>{esc(tech)}</i>"
            w.title_row(left)
            for point in as_list(pick(item, "points", "description", "details", "features")):
                if clean(point):
                    w.bullet(highlight(point, kw))
            w.space(4)
        else:
            text = clean(item)
            if not text:
                continue
            lead, rest = lead_split(text, [": ", " - ", " \u2013 "])
            if rest:
                w.bullet(f"<b>{esc(lead)}:</b> " + highlight(rest, kw))
            else:
                w.bullet(highlight(text, kw))
            w.space(2)
    return True


def render_certifications(w, certs, kw):
    items = as_list(certs)
    if not items:
        return False
    w.section("Certifications")
    for item in items:
        if isinstance(item, dict):
            name = clean(pick(item, "name", "title", "certification"))
            issuer = clean(pick(item, "issuer", "organization", "provider"))
            year = clean(pick(item, "year", "date", "duration"))
            if not name:
                continue
            markup = f"<b>{esc(name)}</b>"
            if issuer:
                markup += f" \u2013 {esc(issuer)}"
            if year:
                markup += f" ({esc(year)})"
            w.bullet(markup)
        else:
            text = clean(item)
            if text:
                lead, rest = lead_split(text, [" - ", " \u2013 ", " | ", ", "])
                w.bullet(f"<b>{esc(lead)}</b>" + (f" \u2013 {esc(rest)}" if rest else ""))
    return True


def create_pdf(user_data, ai_content):
    buffer = io.BytesIO()
    name = clean(user_data.get("name")) or "Your Name"

    w = ResumeWriter(buffer, title=f"{name} - Resume", author=name)

    # Header: name + contact details, centered
    contact = [
        ("email", pick(user_data, "email")),
        ("text", pick(user_data, "phone", "mobile")),
        ("text", pick(user_data, "location", "city", "address")),
        ("url", pick(user_data, "linkedin")),
        ("url", pick(user_data, "github")),
        ("url", pick(user_data, "portfolio", "website")),
    ]
    w.header(name, [(k, v) for k, v in contact if clean(v)])

    keywords = collect_keywords(ai_content.get("skills"))

    summary = clean(ai_content.get("summary"))
    if summary:
        w.section("Professional Summary")
        w.text(highlight(summary, keywords))

    objective = clean(ai_content.get("objective"))
    if objective:
        w.section("Career Objective")
        w.text(highlight(objective, keywords))

    render_skills(w, ai_content.get("skills"))
    render_education(w, ai_content.get("education"), keywords)
    render_experience(w, ai_content.get("experience"), keywords)
    render_projects(w, ai_content.get("projects"), keywords)
    render_certifications(w, ai_content.get("certifications"), keywords)

    w.finish()
    buffer.seek(0)
    return buffer


# ----------------------------------------------------------------------
# 6.  ROUTES  (unchanged API, same index.htm)
# ----------------------------------------------------------------------
@app.route("/")
def home():
    return render_template("index.htm")


@app.route("/api/generate-resume", methods=["POST"])
def generate_resume():
    try:
        user_data = request.get_json()

        if not user_data or not user_data.get("name"):
            return jsonify({"error": "Please provide your name."}), 400

        ai_content = generate_resume_content(user_data)
        pdf_buffer = create_pdf(user_data, ai_content)

        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="My_Resume.pdf",
        )

    except requests.RequestException:
        return jsonify({
            "error": "Unable to connect to Ollama. Check whether it is running."
        }), 503

    except (ValueError, KeyError):
        return jsonify({"error": "Unable to generate valid resume content."}), 500

    except Exception:
        app.logger.exception("Resume generation failed")
        return jsonify({
            "error": "Something went wrong while generating your resume."
        }), 500


if __name__ == "__main__":
    app.run(debug=True)
