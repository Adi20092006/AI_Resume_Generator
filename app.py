
from flask import Flask, request, jsonify, send_file, render_template
import requests
import json
import io

from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)
from reportlab.lib.styles import getSampleStyleSheet

app = Flask(__name__)

OLLAMA_URL = "http://localhost:11434/api/generate"

def generate_resume_content(user_data):

    prompt = f"""
    You are a professional resume writer.

    Create professional resume content using
    ONLY the information provided below.

    Do not invent qualifications, experience,
    skills or achievements.

    User information:
    {json.dumps(user_data, indent=2)}

    Return ONLY valid JSON in this format:

    {{
        "summary": "Professional summary",
        "objective": "Career objective",
        "skills": ["Skill 1", "Skill 2"],
        "education": ["Education details"],
        "experience": ["Experience details"],
        "projects": ["Project details"],
        "certifications": ["Certification details"]
    }}
    """

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": "llama3.2",
            "prompt": prompt,
            "stream": False,
            "format": "json"
        },
        timeout=180
    )

    response.raise_for_status()

    result = response.json()
    return json.loads(result["response"])

def create_pdf(user_data, ai_content):

    buffer = io.BytesIO()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph(
            user_data.get("name", "Your Name"),
            styles["Title"]
        )
    )

    contact = (
        user_data.get("email", "") + " | " +
        user_data.get("phone", "")
    )

    elements.append(Paragraph(contact, styles["Normal"]))
    elements.append(Spacer(1, 20))

    sections = [
        ("Professional Summary", "summary"),
        ("Career Objective", "objective"),
        ("Technical Skills", "skills"),
        ("Education", "education"),
        ("Experience", "experience"),
        ("Projects", "projects"),
        ("Certifications", "certifications")
    ]

    for heading, key in sections:

        elements.append(
            Paragraph(heading, styles["Heading2"])
        )

        content = ai_content.get(key, "")

        if isinstance(content, list):
            for item in content:
                elements.append(
                    Paragraph(
                        "• " + str(item),
                        styles["Normal"]
                    )
                )
        else:
            elements.append(
                Paragraph(str(content), styles["Normal"])
            )

        elements.append(Spacer(1, 12))

    pdf.build(elements)

    buffer.seek(0)
    return buffer

@app.route("/")
def home():
    return render_template("index.htm")

@app.route("/api/generate-resume", methods=["POST"])
def generate_resume():

    try:
        user_data = request.get_json()

        if not user_data or not user_data.get("name"):
            return jsonify({
                "error": "Please provide your name."
            }), 400

        ai_content = generate_resume_content(user_data)

        pdf_buffer = create_pdf(user_data, ai_content)

        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="My_Resume.pdf"
        )

    except requests.RequestException:
        return jsonify({
            "error": "Unable to connect to Ollama. Check whether it is running."
        }), 503

    except (ValueError, KeyError):
        return jsonify({
            "error": "Unable to generate valid resume content."
        }), 500

    except Exception:
        app.logger.exception("Resume generation failed")
        return jsonify({
            "error": "Something went wrong while generating your resume."
        }), 500

if __name__ == "__main__":
    app.run(debug=True)