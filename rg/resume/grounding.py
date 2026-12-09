"""
Anti-fabrication layer.

Takes the model's JSON and the user's own data, keeps only what the user's data
supports, and returns a patch in the browser's flat "doc" shape.
"""
import re

from .docmodel import (clean, has_term, numbers_in, parse_skills, skills_to_text,
                       source_text, split_items, split_lines)

FIRST_PERSON = re.compile(r"^\s*(i|my|we|our)\b", re.I)
EXPERIENCE_CLAIM = re.compile(
    r"\b(\d+\+?\s+years?|years of (?:professional )?experience|seasoned|veteran|"
    r"extensive (?:professional )?experience)\b", re.I)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _numbers_ok(text, allowed):
    return numbers_in(text) <= allowed


def _good_bullet(text, allowed):
    t = clean(text)
    if not t or len(t) > 260 or len(t.split()) > 40:
        return None
    if FIRST_PERSON.match(t) or not _numbers_ok(t, allowed):
        return None
    return t.rstrip()


def _summary(ai_value, allowed, has_experience, warnings):
    text = clean(ai_value)
    if not text:
        return None
    keep = []
    for s in SENTENCE_SPLIT.split(text):
        if FIRST_PERSON.match(s) or not _numbers_ok(s, allowed):
            continue
        if not has_experience and EXPERIENCE_CLAIM.search(s):
            continue
        keep.append(s.strip())
    if len(keep) < len(SENTENCE_SPLIT.split(text)):
        warnings.append("Some summary sentences were removed because they were not supported by your data.")
    out = " ".join(keep).strip()
    return out[:700] or None


def _skills(ai_groups, doc, src, warnings):
    groups, seen, removed = [], set(), []
    for g in ai_groups if isinstance(ai_groups, list) else []:
        if not isinstance(g, dict):
            continue
        items = []
        for it in split_items(g.get("items")):
            if len(it) > 40:
                continue
            if it.lower() in seen:
                continue
            if has_term(src, it):
                seen.add(it.lower())
                items.append(it)
            else:
                removed.append(it)
        if items:
            groups.append({"category": clean(g.get("category"))[:40], "items": items})
    if removed:
        warnings.append("Removed skills that were not in your input: " + ", ".join(removed[:8]) + ".")
    # never lose a skill the user typed
    leftover = []
    for g in parse_skills(doc.get("skills")):
        for it in g["items"]:
            if it.lower() not in seen:
                seen.add(it.lower())
                leftover.append(it)
    if leftover:
        groups.append({"category": "Other Skills" if groups else "", "items": leftover})
    return skills_to_text(groups) if groups else None


def _entries(ai_list, doc_entries, allowed, label, warnings):
    out, rejected = [], False
    ai_list = ai_list if isinstance(ai_list, list) else []
    for i, entry in enumerate(doc_entries):
        original = split_lines(entry.get("description"))
        new = dict(entry)
        if not original:                      # no notes from the user: write nothing
            out.append(new)
            continue
        raw = ai_list[i].get("points") if i < len(ai_list) and isinstance(ai_list[i], dict) else None
        pts = []
        for p in split_lines(raw if isinstance(raw, list) else []):
            good = _good_bullet(p, allowed)
            if good:
                pts.append(good)
            else:
                rejected = True
        pts = pts[:6]
        new["description"] = "\n".join(pts or original)
        if not pts:
            rejected = True
        out.append(new)
    if rejected:
        warnings.append(f"Some AI-written {label} bullets were discarded (kept your original wording) because they contained details not found in your input.")
    return out


TASKS = ("summary", "skills", "experience", "projects", "achievements")


def apply_ai(doc, ai, tasks):
    """Return (patch, warnings, extras). `patch` uses doc field names."""
    src = source_text(doc)
    allowed = numbers_in(src)
    warnings, patch, extras = [], {}, {}

    if "summary" in tasks:
        s = _summary(ai.get("summary"), allowed, bool(doc.get("experience")), warnings)
        if s:
            patch["summary"] = s
    if "skills" in tasks:
        sk = _skills(ai.get("skills"), doc, src, warnings)
        if sk:
            patch["skills"] = sk
        have = " ".join(i for g in parse_skills(patch.get("skills") or doc.get("skills"))
                        for i in g["items"]).lower()
        sugg = [s for s in split_items(ai.get("suggested_skills"))
                if len(s) <= 40 and not has_term(have, s)][:5]
        if sugg:
            extras["suggested_skills"] = sugg
    for key in ("experience", "projects"):
        if key in tasks and doc.get(key):
            patch[key] = _entries(ai.get(key), doc[key], allowed, key, warnings)
    if "achievements" in tasks and clean(doc.get("achievements")):
        pts = [g for g in (_good_bullet(a, allowed) for a in split_lines(ai.get("achievements")))
               if g][:8]
        if pts:
            patch["achievements"] = "\n".join(pts)
    return patch, warnings, extras
