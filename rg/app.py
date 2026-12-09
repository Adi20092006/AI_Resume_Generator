"""
AI Resume Builder  (Flask + Ollama llama3.2 + ReportLab)

Routes
  GET  /                      landing page
  GET  /builder               resume builder dashboard
  GET  /api/health            Ollama / model status
  GET  /api/templates         template definitions (used by the live preview)
  POST /api/improve           improve one or more sections (or all) with AI
  POST /api/analyze-jd        extract + compare job-description keywords
  POST /api/ats-score         estimated ATS readiness for the current resume
  POST /api/pdf               render the current resume as a PDF
  POST /api/generate-resume   original one-shot route (kept for compatibility)

Run:  pip install -r requirements.txt   then   python app.py
"""
import os

from flask import Flask, jsonify, render_template, request, send_file

from resume import ai_service, ats
from resume import ollama_client as llm
from resume.docmodel import normalize
from resume.pdf import create_pdf
from resume.templates import public_templates
from resume.validation import ValidationError, sanitize_doc, sanitize_keywords

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024  # 0.5 MB is plenty for a resume


def body():
    data = request.get_json(silent=True)
    if data is None:
        raise ValidationError("Send JSON data (Content-Type: application/json).")
    return data


def file_name(name):
    import re
    safe = re.sub(r"[^\w\s-]", "", name or "").strip().replace(" ", "_")
    return (safe or "My") + "_Resume.pdf"


# ------------------------------------------------------------------ pages
@app.route("/")
def landing():
    return render_template("index.htm")


@app.route("/builder")
def builder():
    return render_template("builder.htm")


# ------------------------------------------------------------------ API
@app.get("/api/health")
def health():
    return jsonify(llm.health())


@app.get("/api/templates")
def templates():
    return jsonify(public_templates())


@app.post("/api/improve")
def improve():
    data = body()
    doc = sanitize_doc(data.get("doc"))
    section = data.get("section", "all")
    tasks = (["summary", "skills", "experience", "projects", "achievements"]
             if section == "all" else [section])
    keywords = sanitize_keywords(data.get("keywords"))
    if not keywords and doc["job_description"]:
        kw = ats.fallback_keywords(doc["job_description"])
        keywords = [k for k, _ in ats.flat_keywords(kw)]
    result = ai_service.improve(doc, tasks, keywords)
    return jsonify(result)


@app.post("/api/analyze-jd")
def analyze_jd():
    data = body()
    doc = sanitize_doc(data.get("doc"))
    jd = doc["job_description"]
    if len(jd) < 40:
        raise ValidationError("Paste the full job description (at least a few sentences).")
    keywords, source = ai_service.analyze_jd(doc, jd)
    matched, missing, pct = ats.match_keywords(normalize(doc), keywords)
    return jsonify({"keywords": keywords, "source": source, "matched": matched,
                    "missing": missing, "match_pct": pct})


@app.post("/api/ats-score")
def ats_score():
    data = body()
    doc = sanitize_doc(data.get("doc"))
    kw = data.get("keywords")
    keywords = ats.clean_keywords(kw) if isinstance(kw, dict) else None
    if not keywords and doc["job_description"]:
        keywords = ats.fallback_keywords(doc["job_description"])
    pdf = create_pdf(doc, doc["template"]).getvalue()
    text, pages = ats.extract_pdf_text(pdf)
    return jsonify(ats.analyze(doc, keywords, text, pages))


@app.post("/api/pdf")
def pdf():
    doc = sanitize_doc(body().get("doc"), require_contact=True)
    return send_file(create_pdf(doc, doc["template"]), mimetype="application/pdf",
                     as_attachment=True, download_name=file_name(doc["name"]))


@app.post("/api/generate-resume")
def generate_resume_legacy():
    """Original API: form data in, PDF out (AI improves everything first)."""
    doc = sanitize_doc(body(), require_contact=True)
    try:
        result = ai_service.improve(doc, ["summary", "skills", "experience", "projects",
                                          "achievements"])
        doc.update(result["patch"])
    except llm.InvalidAIResponse:
        pass  # still deliver a PDF from the user's own words
    return send_file(create_pdf(doc, doc["template"]), mimetype="application/pdf",
                     as_attachment=True, download_name=file_name(doc["name"]))


# ------------------------------------------------------------------ errors
@app.errorhandler(ValidationError)
def on_validation(err):
    return jsonify({"error": str(err)}), 400


@app.errorhandler(llm.AIError)
def on_ai(err):
    return jsonify({"error": err.message}), err.status


@app.errorhandler(413)
def too_big(_):
    return jsonify({"error": "That request is too large."}), 413


@app.errorhandler(404)
def not_found(_):
    return jsonify({"error": "Not found."}), 404


@app.errorhandler(405)
def bad_method(_):
    return jsonify({"error": "Method not allowed."}), 405


@app.errorhandler(Exception)
def on_error(err):
    from werkzeug.exceptions import HTTPException
    if isinstance(err, HTTPException):
        return jsonify({"error": err.description}), err.code
    app.logger.exception("Unhandled error")
    return jsonify({"error": "Something went wrong. Please try again."}), 500


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
