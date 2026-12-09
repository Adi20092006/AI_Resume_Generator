"""
Document model shared by validation, AI grounding, ATS scoring and the PDF.

The browser edits a flat "doc" (plain strings, easy to put in form fields).
`normalize()` turns a doc into a structured "resume" (lists, points, groups)
that every other module works with.
"""
import re

PLACEHOLDERS = {"n/a", "na", "none", "null", "not available", "to be updated", "-", ""}

SECTION_LABELS = {
    "summary": "Professional Summary",
    "experience": "Work Experience",
    "education": "Education",
    "skills": "Technical Skills",
    "projects": "Projects",
    "certifications": "Certifications",
    "achievements": "Achievements",
    "languages": "Languages",
}

# Groups of equivalent spellings, used for keyword matching.
ALIAS_GROUPS = [
    {"javascript", "js", "ecmascript"}, {"typescript", "ts"},
    {"node.js", "nodejs", "node js", "node"}, {"react", "reactjs", "react.js"},
    {"vue", "vue.js", "vuejs"}, {"angular", "angularjs"},
    {"postgresql", "postgres"}, {"mongodb", "mongo"}, {"mysql", "my sql"},
    {"machine learning", "ml"}, {"artificial intelligence", "ai"},
    {"deep learning", "dl"}, {"natural language processing", "nlp"},
    {"object-oriented programming", "object oriented programming", "oop", "oops",
     "object-oriented"},
    {"amazon web services", "aws"}, {"google cloud", "gcp", "google cloud platform"},
    {"rest api", "rest apis", "restful api", "restful apis", "rest"},
    {"ci/cd", "cicd", "ci cd", "continuous integration"},
    {"html", "html5"}, {"css", "css3"}, {"c++", "cpp"},
    {"data structures and algorithms", "dsa", "data structures", "algorithms"},
    {"version control", "git"}, {"problem solving", "problem-solving"},
    {"team work", "teamwork", "collaboration"},
    {"communication", "communication skills"},
    {"scikit-learn", "sklearn", "scikit learn"}, {"golang", "go"},
    {"kubernetes", "k8s"}, {"user interface", "ui"}, {"user experience", "ux"},
]
_ALIAS = {}
for _g in ALIAS_GROUPS:
    for _t in _g:
        _ALIAS.setdefault(_t, set()).update(_g)


def variants(term):
    t = re.sub(r"\s+", " ", (term or "").strip().lower())
    return _ALIAS.get(t, {t}) | {t}


def has_term(text_lower, term):
    """True if `term` (or an equivalent spelling) appears as a whole token."""
    for v in variants(term):
        if not v:
            continue
        left = r"(?<![\w+#])" if v.startswith(".") else r"(?<![\w+#.])"
        pattern = left + re.escape(v) + r"(?![\w+#])"
        if re.search(pattern, text_lower):
            return True
    return False


def clean(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(clean(v) for v in value if clean(v))
    text = str(value).strip()
    return "" if text.lower() in PLACEHOLDERS else text


def split_lines(value):
    """Multi-line text or list -> list of non-empty lines without bullet marks."""
    if isinstance(value, (list, tuple)):
        raw = [clean(v) for v in value]
    else:
        raw = re.split(r"[\r\n]+", str(value or ""))
    out = []
    for line in raw:
        line = re.sub(r"^\s*(?:[-*\u2022\u2013\u25cf\u25aa]+|\d+[.)])\s*", "", line).strip()
        if clean(line):
            out.append(line)
    return out


def split_items(value):
    if isinstance(value, (list, tuple)):
        parts = [clean(v) for v in value]
    else:
        parts = re.split(r"[,;|\n]+", str(value or ""))
    seen, out = set(), []
    for p in parts:
        p = p.strip()
        if len(p) >= 1 and p.lower() not in seen and clean(p):
            seen.add(p.lower())
            out.append(p)
    return out


def parse_skills(value):
    """'Languages: Python, Java' lines or a plain comma list -> groups."""
    if isinstance(value, list):  # already grouped
        return [{"category": clean(g.get("category")), "items": split_items(g.get("items"))}
                for g in value if isinstance(g, dict) and split_items(g.get("items"))]
    groups, plain = [], []
    for line in re.split(r"[\r\n]+", str(value or "")):
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            label, items = line.split(":", 1)
            items = split_items(items)
            if items:
                groups.append({"category": label.strip(), "items": items})
        else:
            plain.extend(split_items(line))
    if plain:
        groups.append({"category": "" if not groups else "Other Skills", "items": plain})
    return groups


def skills_to_text(groups):
    lines = []
    for g in groups:
        items = ", ".join(g.get("items", []))
        if not items:
            continue
        lines.append(f"{g['category']}: {items}" if g.get("category") else items)
    return "\n".join(lines)


def normalize(doc):
    """Flat doc -> structured resume used for rendering and scoring."""
    d = doc or {}
    contact = {k: clean(d.get(k)) for k in
               ("name", "email", "phone", "location", "linkedin", "github")}
    return {
        "contact": contact,
        "summary": clean(d.get("summary")),
        "skills": parse_skills(d.get("skills")),
        "education": [
            {k: clean(e.get(k)) for k in ("degree", "institution", "duration", "score")}
            for e in (d.get("education") or []) if isinstance(e, dict)
            and (clean(e.get("degree")) or clean(e.get("institution")))],
        "experience": [
            {"role": clean(e.get("role")), "organization": clean(e.get("organization")),
             "duration": clean(e.get("duration")),
             "points": split_lines(e.get("description", e.get("points")))}
            for e in (d.get("experience") or []) if isinstance(e, dict)
            and (clean(e.get("role")) or clean(e.get("organization")))],
        "projects": [
            {"name": clean(e.get("name")), "technologies": clean(e.get("technologies")),
             "points": split_lines(e.get("description", e.get("points")))}
            for e in (d.get("projects") or []) if isinstance(e, dict) and clean(e.get("name"))],
        "certifications": [
            {k: clean(e.get(k)) for k in ("name", "issuer", "year")}
            for e in (d.get("certifications") or []) if isinstance(e, dict)
            and clean(e.get("name"))],
        "achievements": split_lines(d.get("achievements")),
        "languages": split_items(d.get("languages")),
    }


def resume_text(resume):
    """All resume text as one lowercase string (for keyword matching)."""
    parts = [resume["summary"]]
    for g in resume["skills"]:
        parts += [g.get("category", "")] + g["items"]
    for e in resume["education"]:
        parts += list(e.values())
    for e in resume["experience"]:
        parts += [e["role"], e["organization"]] + e["points"]
    for e in resume["projects"]:
        parts += [e["name"], e["technologies"]] + e["points"]
    for e in resume["certifications"]:
        parts += list(e.values())
    parts += resume["achievements"] + resume["languages"]
    return "\n".join(p for p in parts if p).lower()


def source_text(doc):
    """Everything the user actually typed (used to check AI output)."""
    r = normalize(doc)
    text = resume_text(r) + "\n" + clean((doc or {}).get("career_interest")).lower()
    return text


NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text):
    return {n.replace(",", "") for n in NUM_RE.findall(text or "")}
