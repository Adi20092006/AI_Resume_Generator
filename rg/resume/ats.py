"""
Estimated ATS-readiness analysis.

Everything here is deterministic (keyword overlap, structure, formatting and
readability checks) so scores are explainable and repeatable. The language
model is only used elsewhere to *extract* job-description keywords.
"""
import io
import re

from .docmodel import (SECTION_LABELS, has_term, normalize, resume_text, numbers_in)

DISCLAIMER = ("This is an estimated compatibility indicator based on keyword overlap, "
              "structure, formatting and readability checks. Companies use different ATS "
              "platforms and screening criteria, so no score guarantees that a resume "
              "will pass or be selected.")

TECH_TERMS = [
    "python", "java", "javascript", "typescript", "c", "c++", "c#", "go", "rust", "php", "ruby",
    "kotlin", "swift", "sql", "nosql", "html", "css", "react", "angular", "vue", "node.js",
    "express", "django", "flask", "fastapi", "spring boot", "spring", ".net", "laravel",
    "mysql", "postgresql", "mongodb", "sqlite", "oracle", "redis", "firebase", "aws", "azure",
    "gcp", "docker", "kubernetes", "git", "github", "gitlab", "jenkins", "ci/cd", "linux",
    "bash", "rest api", "graphql", "microservices", "agile", "scrum", "jira",
    "machine learning", "deep learning", "nlp", "computer vision", "tensorflow", "pytorch",
    "scikit-learn", "pandas", "numpy", "data analysis", "data science", "data visualization",
    "power bi", "tableau", "excel", "statistics", "etl", "hadoop", "spark", "tailwind",
    "bootstrap", "webpack", "junit", "pytest", "selenium", "postman", "figma",
    "object-oriented programming", "data structures and algorithms", "design patterns",
    "unit testing", "cloud computing", "devops", "cybersecurity", "networking", "android",
    "ios", "flutter", "react native",
]
_TECH = TECH_TERMS
SOFT_VOCAB = ["communication", "teamwork", "leadership", "problem solving", "critical thinking",
              "time management", "adaptability", "collaboration", "creativity",
              "attention to detail", "analytical", "ownership", "mentoring"]

ACTION_VERBS = set("""developed built designed implemented created led managed automated analyzed
engineered optimized improved integrated deployed delivered launched maintained tested debugged
configured collaborated coordinated conducted streamlined reduced increased architected migrated
produced wrote refactored documented trained mentored organized researched presented established
executed supported monitored resolved evaluated enhanced constructed developed drafted initiated
modeled secured scaled simplified validated visualized contributed assisted operated participated
organised achieved won secured earned completed demonstrated applied utilized leveraged""".split())

STD_HEADINGS = [SECTION_LABELS[k] for k in
                ("summary", "experience", "education", "skills", "projects")]
KEYWORD_GROUPS = ("technical_skills", "industry_keywords", "soft_skills")
WEIGHTS = {"keywords": 30, "structure": 10, "completeness": 15, "skills": 10,
           "experience": 15, "formatting": 10, "readability": 10}
LABELS = {"keywords": "Keyword & job match", "structure": "Resume structure",
          "completeness": "Section completeness", "skills": "Skills relevance",
          "experience": "Experience relevance", "formatting": "Formatting compatibility",
          "readability": "Readability"}


# ---------------------------------------------------------------- keywords
DISPLAY = {"javascript": "JavaScript", "typescript": "TypeScript", "node.js": "Node.js",
           "mysql": "MySQL", "postgresql": "PostgreSQL", "mongodb": "MongoDB", "sqlite": "SQLite",
           "github": "GitHub", "gitlab": "GitLab", "scikit-learn": "scikit-learn", ".net": ".NET",
           "tensorflow": "TensorFlow", "pytorch": "PyTorch", "fastapi": "FastAPI",
           "graphql": "GraphQL", "rest api": "REST API", "power bi": "Power BI",
           "devops": "DevOps", "numpy": "NumPy", "ci/cd": "CI/CD", "nlp": "NLP", "sql": "SQL",
           "nosql": "NoSQL", "aws": "AWS", "gcp": "GCP", "etl": "ETL", "ios": "iOS",
           "html": "HTML", "css": "CSS", "php": "PHP", "c++": "C++", "c#": "C#",
           "jira": "Jira", "junit": "JUnit", "pytest": "pytest"}


def _display(term):
    return DISPLAY.get(term, term.title() if " " in term or term.isalpha() else term)


def _dedupe_alias(terms):
    out = []
    for t in terms:
        if not any(has_term(o, t) for o in out):
            out.append(t)
    return out


def fallback_keywords(jd_text):
    low = (jd_text or "").lower()
    tech = [_display(t) for t in _TECH if has_term(low, t)]
    soft = [_display(t) for t in _dedupe_alias([s for s in SOFT_VOCAB if has_term(low, s)])]
    return {"job_title": "", "technical_skills": tech[:25], "soft_skills": soft[:8],
            "qualifications": [], "industry_keywords": [], "advice": []}


def clean_keywords(ai):
    out = {"job_title": str(ai.get("job_title", ""))[:80]}
    for key, cap in (("technical_skills", 25), ("soft_skills", 8), ("qualifications", 6),
                     ("industry_keywords", 12), ("advice", 5)):
        vals, seen = [], set()
        raw = ai.get(key)
        for v in raw if isinstance(raw, list) else []:
            t = re.sub(r"\s+", " ", str(v)).strip()[:160 if key == "advice" else 60]
            if t and t.lower() not in seen:
                seen.add(t.lower())
                vals.append(t)
        out[key] = vals[:cap]
    return out


def flat_keywords(kw):
    seen, out = set(), []
    for g in KEYWORD_GROUPS:
        for k in kw.get(g, []):
            if k.lower() not in seen:
                seen.add(k.lower())
                out.append((k, 2 if g == "technical_skills" else 1))
    return out


def match_keywords(resume, kw):
    text = resume_text(resume)
    flat = flat_keywords(kw)
    matched = [k for k, _ in flat if has_term(text, k)]
    missing = [k for k, _ in flat if k not in matched]
    total = sum(w for _, w in flat)
    got = sum(w for k, w in flat if k in matched)
    pct = round(100 * got / total) if total else None
    return matched, missing, pct


# ---------------------------------------------------------------- PDF text
def extract_pdf_text(pdf_bytes):
    """(text, pages) using pypdf if installed, else (None, None)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, None
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return "\n".join((p.extract_text() or "") for p in reader.pages), len(reader.pages)
    except Exception:
        return "", 0


# ---------------------------------------------------------------- scoring
def _bullets(resume):
    pts = []
    for e in resume["experience"] + resume["projects"]:
        pts += e["points"]
    return pts


def _first_word(s):
    m = re.match(r"[A-Za-z]+", s.strip())
    return m.group(0).lower() if m else ""


def analyze(doc, keywords=None, pdf_text=None, pages=None):
    r = normalize(doc)
    c = r["contact"]
    bullets = _bullets(r)
    issues, missing_sections, tips = [], [], []
    scores = {}
    kw = keywords if keywords and flat_keywords(keywords) else None

    # keywords
    matched, missing, pct = ([], [], None)
    if kw:
        matched, missing, pct = match_keywords(r, kw)
        scores["keywords"] = pct
        if missing:
            tips.append("Missing keywords from the job description: " + ", ".join(missing[:8]) +
                        ". Add one only if you genuinely have that skill or experience.")

    # completeness
    need = {"Contact details": all(c[k] for k in ("name", "email", "phone")),
            "Professional Summary": bool(r["summary"]),
            "Education": bool(r["education"]),
            "Technical Skills": bool(r["skills"]),
            "Work Experience or Projects": bool(r["experience"] or r["projects"])}
    scores["completeness"] = round(100 * sum(need.values()) / len(need))
    for label, ok in need.items():
        if not ok:
            missing_sections.append({"name": label, "required": True})
    for key, label in (("certifications", "Certifications"), ("achievements", "Achievements"),
                       ("languages", "Languages")):
        if not r[key]:
            missing_sections.append({"name": label, "required": False})
    if not r["summary"]:
        tips.append("Add a professional summary: recruiters and ATS parsers read it first.")

    # structure
    s = 100
    for k, label in (("email", "email address"), ("phone", "phone number"), ("name", "name")):
        if not c[k]:
            s -= 20
            issues.append(f"Contact details are missing your {label}.")
    if not r["experience"] and not r["projects"]:
        s -= 15
    if not r["education"]:
        s -= 15
    if re.search(r"\b(n/?a|lorem|todo|tbd)\b", resume_text(r)):
        s -= 15
        issues.append("Placeholder text (N/A, TBD...) was found in the resume.")
    scores["structure"] = max(0, s)

    # skills relevance
    n_skills = sum(len(g["items"]) for g in r["skills"])
    base = min(100, round(100 * n_skills / 8)) if n_skills < 8 else (100 if n_skills <= 25 else 80)
    if n_skills < 5:
        tips.append("List more of the tools and technologies you really use (aim for 8 or more).")
    if kw and kw.get("technical_skills"):
        skill_text = " ".join(i for g in r["skills"] for i in g["items"]).lower()
        tech = kw["technical_skills"]
        cov = round(100 * sum(has_term(skill_text, t) for t in tech) / len(tech))
        base = round(0.5 * base + 0.5 * cov)
    scores["skills"] = base

    # experience relevance
    if bullets:
        verbs = sum(_first_word(b) in ACTION_VERBS for b in bullets) / len(bullets)
        lengths = sum(6 <= len(b.split()) <= 25 for b in bullets) / len(bullets)
        count = min(1.0, len(bullets) / 5)
        exp = round(100 * (0.35 * verbs + 0.25 * lengths + 0.40 * count))
        if verbs < 0.7:
            tips.append("Start each bullet with an action verb such as Developed, Built or Implemented.")
        if lengths < 0.8:
            tips.append("Keep bullets between 6 and 25 words.")
        if kw:
            low = [b.lower() for b in bullets]
            inb = sum(any(has_term(b, k) for b in low) for k, _ in flat_keywords(kw))
            exp = round(0.7 * exp + 0.3 * min(100, 100 * inb / max(1, len(flat_keywords(kw)))))
        if not any(numbers_in(b) for b in bullets):
            tips.append("If you have measurable results (users, percentages, time saved), add the real numbers. Never estimate them.")
    else:
        exp = 0
        tips.append("Add bullet points describing what you built or did in your projects or experience.")
    scores["experience"] = exp

    # formatting
    f = 100
    if pdf_text is None:
        notes = "PDF text extraction not available (install pypdf for a real check)."
    else:
        notes = ""
        if len(pdf_text.strip()) < 80:
            f -= 60
            issues.append("Little or no text could be extracted from the PDF.")
        if re.search(r"[\ufffd\ue000-\uf8ff]", pdf_text):
            f -= 25
            issues.append("Some characters in the PDF could not be read as text.")
        if c["email"] and c["email"].lower() not in pdf_text.lower().replace(" ", ""):
            f -= 15
            issues.append("Your email address is not cleanly readable in the PDF text.")
        pos = [pdf_text.lower().find(h.lower()) for h in STD_HEADINGS
               if h.lower() in pdf_text.lower()]
        if pos != sorted(pos) and False:
            f -= 10
        if pages and pages > 2:
            f -= 20
            issues.append(f"The resume runs to {pages} pages. One to two pages is best.")
    scores["formatting"] = max(0, f)

    # readability
    rd = 100
    if bullets:
        avg = sum(len(b.split()) for b in bullets) / len(bullets)
        if avg > 25:
            rd -= 25
        if avg < 7:
            rd -= 15
        firsts = [_first_word(b) for b in bullets]
        if any(firsts.count(w) > 2 for w in set(firsts) if w):
            rd -= 15
            tips.append("Vary the opening verbs of your bullets; some are repeated.")
        if any(re.match(r"\s*(i|my|we)\b", b, re.I) for b in bullets):
            rd -= 20
            issues.append("Some bullets use first-person words (I, my, we).")
    wc = len(r["summary"].split())
    if r["summary"] and not 25 <= wc <= 80:
        rd -= 20
        tips.append(f"Your summary is {wc} words; 30 to 60 reads best.")
    scores["readability"] = max(0, rd)

    # combine
    active = {k: v for k, v in scores.items() if v is not None}
    wsum = sum(WEIGHTS[k] for k in active)
    overall = round(sum(active[k] * WEIGHTS[k] for k in active) / wsum) if wsum else 0
    band = "Strong" if overall >= 80 else "Good" if overall >= 65 else "Needs work" if overall >= 45 else "Weak"

    breakdown = [{"key": k, "label": LABELS[k], "score": active[k],
                  "weight": round(100 * WEIGHTS[k] / wsum)} for k in WEIGHTS if k in active]
    if not kw:
        tips.insert(0, "Paste a job description to unlock keyword matching and a targeted score.")
    return {
        "overall": overall, "band": band, "keyword_match": pct, "has_job_description": bool(kw),
        "breakdown": breakdown, "matched_keywords": matched, "missing_keywords": missing,
        "formatting_issues": issues, "formatting_note": notes,
        "missing_sections": missing_sections, "suggestions": tips[:10],
        "disclaimer": DISCLAIMER,
    }
