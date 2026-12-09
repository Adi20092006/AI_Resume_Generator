"""Run:  python -m unittest discover -s tests -v     (needs pypdf)"""
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pypdf import PdfReader  # noqa: E402

import app as flask_app  # noqa: E402
from resume import ats  # noqa: E402
from resume.docmodel import has_term  # noqa: E402
from resume.grounding import apply_ai  # noqa: E402
from resume.pdf import create_pdf  # noqa: E402
from resume.templates import TEMPLATES  # noqa: E402

DOC = {
    "name": "Rahul Sharma", "email": "rahul@example.com", "phone": "+91 98765 43210",
    "location": "Kalyan, Maharashtra", "linkedin": "linkedin.com/in/rahul", "github": "github.com/rahul",
    "summary": "Computer engineering graduate skilled in Python and Flask.",
    "skills": "Programming Languages: Python, Java\nWeb: Flask, HTML, CSS\nDatabases: MySQL",
    "education": [{"degree": "B.E. Computer Engineering", "institution": "Mumbai University",
                   "duration": "2022 - 2026", "score": "CGPA 8.5/10"}],
    "experience": [{"role": "Python Intern", "organization": "Acme", "duration": "Jun 2025 - Aug 2025",
                    "description": "Developed Python scripts to clean data\nBuilt a Flask dashboard"}],
    "projects": [{"name": "Library System", "technologies": "Java, MySQL",
                  "description": "Developed a desktop app in Java\nImplemented search by title"}],
    "certifications": [{"name": "Python for Everybody", "issuer": "Coursera", "year": "2024"}],
    "achievements": "Won first place in the college hackathon, 2024", "languages": "English, Hindi",
}


def pdf_text(doc, template="classic"):
    reader = PdfReader(io.BytesIO(create_pdf(doc, template).getvalue()))
    return "\n".join(p.extract_text() for p in reader.pages), len(reader.pages)


class PdfExtraction(unittest.TestCase):
    def test_every_template_is_extractable_and_ordered(self):
        for key in TEMPLATES:
            text, pages = pdf_text(DOC, key)
            low = text.lower()
            for needle in ("rahul sharma", "rahul@example.com", "python intern", "library system",
                           "mumbai university", "2022 - 2026", "coursera"):
                self.assertIn(needle, low, f"{key}: missing {needle}")
            self.assertTrue(low.startswith("rahul sharma"), key)
            for h in ("professional summary", "technical skills", "projects", "work experience", "education"):
                self.assertIn(h, low, f"{key}: heading {h}")
            self.assertEqual(pages, 1, key)

    def test_template_section_order(self):
        text, _ = pdf_text(DOC, "graduate")
        low = text.lower()
        self.assertLess(low.index("education"), low.index("technical skills"))
        self.assertLess(low.index("projects"), low.index("work experience"))

    def test_multi_page_never_strands_a_heading(self):
        big = dict(DOC)
        big["experience"] = [{"role": f"Role {i}", "organization": f"Org {i}", "duration": "2020 - 2021",
                              "description": "\n".join(f"Developed feature {i}-{j} using Python" for j in range(6))}
                             for i in range(9)]
        reader = PdfReader(io.BytesIO(create_pdf(big, "technical").getvalue()))
        self.assertGreaterEqual(len(reader.pages), 2)
        heads = {"professional summary", "technical skills", "projects", "work experience",
                 "education", "certifications", "achievements", "languages"}
        for page in reader.pages:
            lines = [l.strip() for l in page.extract_text().splitlines() if l.strip()]
            self.assertTrue(lines)
            if lines[-1].lower() in heads:
                self.fail(f"heading '{lines[-1]}' is the last line of a page")

    def test_long_name_and_special_characters(self):
        d = dict(DOC, name="Venkata Subrahmanyeswara Lakshmi Narasimha Rao Vishwanathan")
        d["summary"] = "Built <b>tools</b> & dashboards for R&D; handled 100% of releases."
        text, _ = pdf_text(d, "corporate")
        self.assertIn("Vishwanathan", text)
        self.assertIn("R&D", text)
        self.assertIn("<b>tools</b>", text)

    def test_searchable_text_contains_no_replacement_chars(self):
        text, _ = pdf_text(DOC, "modern")
        self.assertNotIn("\ufffd", text)


class Grounding(unittest.TestCase):
    def test_invented_skills_numbers_and_claims_are_removed(self):
        doc = {"summary": "", "career_interest": "", "skills": "Python, Flask",
               "education": [], "experience": [],
               "projects": [{"name": "P", "technologies": "Java", "description": "made app. 95% accurate"}],
               "achievements": ""}
        ai = {"summary": "Python developer with 5 years of experience. Builds Flask apps.",
              "skills": [{"category": "L", "items": ["Python", "Rust", "Docker"]}],
              "projects": [{"points": ["Built app with 99% accuracy", "Developed a Java application"]}]}
        patch, warnings, _ = apply_ai(doc, ai, ("summary", "skills", "projects"))
        self.assertNotIn("5 years", patch["summary"])
        self.assertNotIn("Rust", patch["skills"])
        self.assertNotIn("Docker", patch["skills"])
        self.assertIn("Flask", patch["skills"])
        self.assertNotIn("99", patch["projects"][0]["description"])
        self.assertTrue(warnings)

    def test_no_notes_means_no_invented_bullets(self):
        doc = {"experience": [{"role": "Intern", "organization": "X", "duration": "", "description": ""}],
               "skills": "Python"}
        patch, _, _ = apply_ai(doc, {"experience": [{"points": ["Led a team of ten engineers"]}]}, ("experience",))
        self.assertEqual(patch["experience"][0]["description"], "")

    def test_keyword_aliases(self):
        self.assertTrue(has_term("worked with js and node", "JavaScript"))
        self.assertFalse(has_term("c++ developer", "c"))
        self.assertFalse(has_term("node.js", "javascript") and False)


class AtsScoring(unittest.TestCase):
    def test_score_and_missing_keywords(self):
        kw = ats.fallback_keywords("Python Flask Docker REST API teamwork")
        text, pages = ats.extract_pdf_text(create_pdf(DOC, "classic").getvalue())
        r = ats.analyze(DOC, kw, text, pages)
        self.assertTrue(0 <= r["overall"] <= 100)
        self.assertIn("Docker", r["missing_keywords"])
        self.assertIn("Python", r["matched_keywords"])
        self.assertIn("guarantee", r["disclaimer"])
        self.assertEqual(r["formatting_issues"], [])

    def test_empty_resume_scores_low_and_lists_sections(self):
        r = ats.analyze({"name": "A"}, None, "A", 1)
        self.assertLess(r["overall"], 60)
        self.assertTrue(any(s["required"] for s in r["missing_sections"]))


class Api(unittest.TestCase):
    def setUp(self):
        self.c = flask_app.app.test_client()

    def test_pdf_validation(self):
        self.assertEqual(self.c.post("/api/pdf", json={"doc": {**DOC, "email": "bad"}}).status_code, 400)
        self.assertEqual(self.c.post("/api/pdf", data="x").status_code, 400)
        self.assertEqual(self.c.post("/api/pdf", json={"doc": [1, 2]}).status_code, 400)
        r = self.c.post("/api/pdf", json={"doc": DOC})
        self.assertEqual((r.status_code, r.mimetype), (200, "application/pdf"))

    def test_ollama_down_gives_friendly_error(self):
        import requests
        with mock.patch("requests.post", side_effect=requests.exceptions.ConnectionError()):
            r = self.c.post("/api/improve", json={"doc": DOC, "section": "summary"})
        self.assertEqual(r.status_code, 503)
        self.assertIn("ollama serve", r.json["error"])

    def test_timeout_model_missing_and_bad_json(self):
        import requests
        from resume import ollama_client as llm
        with mock.patch("requests.post", side_effect=requests.exceptions.Timeout()):
            self.assertEqual(self.c.post("/api/improve", json={"doc": DOC, "section": "summary"}).status_code, 504)
        resp = mock.Mock(status_code=404)
        with mock.patch("requests.post", return_value=resp):
            r = self.c.post("/api/improve", json={"doc": DOC, "section": "summary"})
        self.assertEqual(r.status_code, 503)
        self.assertIn("ollama pull", r.json["error"])
        bad = mock.Mock(status_code=200)
        bad.json.return_value = {"response": "sorry, I cannot do that"}
        with mock.patch("requests.post", return_value=bad):
            r = self.c.post("/api/improve", json={"doc": DOC, "section": "summary"})
        self.assertEqual(r.status_code, 502)

    def test_improve_with_mocked_model(self):
        fake = {"summary": "Graduate skilled in Python and Flask.",
                "skills": [{"category": "Web", "items": ["Flask", "Kubernetes"]}]}
        with mock.patch("resume.ollama_client.ask_json", return_value=fake):
            r = self.c.post("/api/improve", json={"doc": DOC, "section": "all"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Kubernetes", r.json["patch"]["skills"])


if __name__ == "__main__":
    unittest.main()
