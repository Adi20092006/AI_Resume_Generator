"""Server-side validation + sanitising of everything the browser sends."""
import re

from .docmodel import clean

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
PHONE_RE = re.compile(r"^[+\d][\d\s().-]*$")
TEMPLATE_KEYS = {"classic", "modern", "corporate", "technical", "graduate"}

LIMITS = {"short": 200, "long": 4000, "jd": 8000, "entries": 12}

ENTRY_FIELDS = {
    "education": ("degree", "institution", "duration", "score"),
    "experience": ("role", "organization", "duration", "description"),
    "projects": ("name", "technologies", "description"),
    "certifications": ("name", "issuer", "year"),
}
TEXT_FIELDS = {  # field -> max length
    "name": 100, "email": 120, "phone": 40, "location": 100, "linkedin": 200,
    "github": 200, "career_interest": 600, "summary": 1500, "skills": 2000,
    "achievements": 2500, "languages": 300,
}


class ValidationError(ValueError):
    status = 400


def _text(value, limit):
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)):
        raise ValidationError("Invalid data format.")
    text = str(value).replace("\x00", "").strip()
    return text[:limit]


def sanitize_doc(payload, require_contact=False):
    """Return a cleaned doc dict or raise ValidationError."""
    if not isinstance(payload, dict):
        raise ValidationError("Send the resume data as a JSON object.")

    doc = {k: _text(payload.get(k), n) for k, n in TEXT_FIELDS.items()}
    doc["job_description"] = _text(payload.get("job_description"), LIMITS["jd"])
    tpl = _text(payload.get("template"), 30) or "classic"
    doc["template"] = tpl if tpl in TEMPLATE_KEYS else "classic"

    for key, fields in ENTRY_FIELDS.items():
        items = payload.get(key) or []
        if not isinstance(items, list):
            raise ValidationError(f"'{key}' must be a list.")
        out = []
        for entry in items[:LIMITS["entries"]]:
            if not isinstance(entry, dict):
                raise ValidationError(f"Invalid entry in '{key}'.")
            clean_entry = {f: _text(entry.get(f), 1800 if f == "description" else 200)
                           for f in fields}
            if any(clean_entry.values()):
                out.append(clean_entry)
        doc[key] = out

    if require_contact:
        if not doc["name"]:
            raise ValidationError("Enter your full name.")
        if not EMAIL_RE.match(doc["email"]):
            raise ValidationError("Enter a valid email address.")
        digits = re.sub(r"\D", "", doc["phone"])
        if len(digits) < 7 or not PHONE_RE.match(doc["phone"]):
            raise ValidationError("Enter a valid phone number.")
    return doc


def sanitize_keywords(value, limit=40):
    """List of short strings (JD keywords)."""
    if not isinstance(value, list):
        return []
    out, seen = [], set()
    for v in value:
        t = clean(v)[:60]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
        if len(out) >= limit:
            break
    return out
