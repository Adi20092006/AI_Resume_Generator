"""
The five resume templates, as plain data.

The same dictionary drives the PDF renderer (resume/pdf.py) and the browser
preview (static/js/preview.js), so both look alike. All templates are single
column, text only, with standard section headings.
"""

BASE = {
    "font": "sans", "body_size": 10, "leading": 13.2, "name_size": 24, "head_size": 11,
    "name_align": "center", "contact_align": "center",
    "accent": "#172554", "text": "#111827", "muted": "#4B5563",
    "heading_case": "upper", "heading_rule": True, "header_rule": True,
    "bold_skills": True, "margin_x": 44, "margin_top": 40, "margin_bottom": 40,
    "section_gap": 10, "entry_gap": 4,
    "order": ["summary", "experience", "education", "skills", "projects",
              "certifications", "achievements", "languages"],
}

TEMPLATES = {
    "classic": {
        "name": "Classic Professional",
        "blurb": "Traditional serif look with centered header. Safe for any industry.",
        "font": "serif", "body_size": 10.5, "leading": 13.6, "name_size": 24,
        "accent": "#111827", "bold_skills": False, "heading_rule": True,
    },
    "modern": {
        "name": "Modern Minimalist",
        "blurb": "Left-aligned header, quiet headings, plenty of white space.",
        "name_align": "left", "contact_align": "left", "name_size": 26,
        "accent": "#2563EB", "heading_case": "title", "heading_rule": False,
        "header_rule": False, "section_gap": 12,
        "order": ["summary", "skills", "experience", "projects", "education",
                  "certifications", "achievements", "languages"],
    },
    "corporate": {
        "name": "Corporate Professional",
        "blurb": "Deep-navy headings with ruled sections. Suits business roles.",
        "accent": "#172554", "name_size": 25, "head_size": 11.5, "body_size": 10,
    },
    "technical": {
        "name": "Technical / Software Developer",
        "blurb": "Skills and projects first, compact spacing for engineers.",
        "name_align": "left", "contact_align": "left", "body_size": 9.8, "leading": 12.6,
        "accent": "#0F766E", "heading_case": "title", "section_gap": 8, "entry_gap": 3,
        "order": ["summary", "skills", "projects", "experience", "education",
                  "certifications", "achievements", "languages"],
    },
    "graduate": {
        "name": "Fresh Graduate / Entry Level",
        "blurb": "Education and projects lead; built for first resumes.",
        "body_size": 10.5, "leading": 13.8, "accent": "#1D4ED8", "section_gap": 11,
        "order": ["summary", "education", "skills", "projects", "experience",
                  "certifications", "achievements", "languages"],
    },
}


def get_theme(key):
    key = key if key in TEMPLATES else "classic"
    theme = dict(BASE)
    theme.update(TEMPLATES[key])
    theme["key"] = key
    return theme


def public_templates():
    """JSON-safe description for the browser."""
    return [dict(get_theme(k)) for k in TEMPLATES]
