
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
    You are an expert professional resume writer and ATS resume optimization specialist.

    Your task is to create a professional, concise, and ATS-friendly resume
    using ONLY the information provided in the user_data.

    IMPORTANT INSTRUCTIONS:

    1. GENERAL RESUME WRITING
    - Write in professional, clear, and grammatically correct English.
    - Use a formal and professional tone.
    - Make the resume suitable for job applications and internship opportunities.
    - Use industry-standard terminology wherever appropriate.
    - Improve the wording and presentation of the provided information.
    - Do not simply copy the raw information. Rewrite and organize it professionally.
    - Prioritize relevant skills, technical knowledge, education, and projects.
    - Avoid unnecessary descriptions, generic statements, and repetitive content.

    2. PROFESSIONAL SUMMARY
    - Write a professional summary of exactly 40-50 words.
    - Base the summary primarily on the user's educational background.
    - Include relevant technical skills and project experience if provided.
    - Clearly communicate the user's academic background and professional interests.
    - Do not claim professional experience if the user is a fresher.

    3. CAREER OBJECTIVE
    - Write a concise and meaningful career objective.
    - Align it with the user's education, technical skills, and career interests.
    - Focus on learning, applying technical knowledge, and contributing to an organization.
    - Avoid generic or exaggerated statements.

    4. TECHNICAL AND OTHER SKILLS
    - Extract all relevant skills from the provided information.
    - Group related skills logically where appropriate.
    - Use standard industry names for technologies, programming languages,
    frameworks, libraries, and tools.
    - Do not include skills that are not explicitly supported by the data.
    - Remove duplicate skills.

    5. EDUCATION
    - Present educational qualifications in a clear and professional format.
    - Preserve institution names, degree names, academic years, and marks
    exactly as provided.
    - Do not assume missing marks, grades, or completion dates.

    6. EXPERIENCE
    - Include internships, employment, or other professional experience
    only if explicitly provided.
    - Present the role, organization, duration, and responsibilities
    wherever the information is available.
    - Do not convert academic projects into professional work experience.
    - If no experience is provided, return an empty array.

    7. PROJECTS
    - Give priority to projects that demonstrate technical knowledge
    and practical implementation.
    - Write concise but meaningful project descriptions.
    - Explain the project's purpose, technologies used, and important
    functionality wherever the information is available.
    - Highlight actual technical contributions rather than simply
    describing what the project is.
    - Do not invent project features, performance metrics, or results.
    - Avoid unnecessary implementation details.

    8. CERTIFICATIONS
    - Include only certifications explicitly mentioned in the data.
    - Preserve certification names and issuing organizations.
    - Do not treat courses, personal projects, or skills as certifications.
    - If no certifications are provided, return an empty array.

    9. ACCURACY AND DATA INTEGRITY
    - Use ONLY the information provided in user_data.
    - Never fabricate qualifications, experience, achievements, skills,
    project results, certifications, or dates.
    - Do not make assumptions to fill missing information.
    - Do not include placeholders such as "Not Available", "N/A",
    or "To be updated".
    - If a section has no supporting information, return an empty array
    for that section.
    - Preserve factual details such as names, dates, marks, and percentages.

    10. ATS OPTIMIZATION
    - Use standard professional terminology and recognizable skill names.
    - Prefer concise bullet-point style descriptions.
    - Avoid tables, columns, graphics, emojis, and decorative symbols.
    - Use clear, keyword-rich descriptions without keyword stuffing.
    - Keep descriptions readable for both recruiters and ATS software.

    OUTPUT REQUIREMENTS:

    Return ONLY valid JSON.
    Do not include Markdown code fences, explanations, comments,
    or any text outside the JSON object.

    Follow this exact structure:

    {{
        "summary": "Professional summary of 40-50 words",
        "objective": "Career objective",
        "skills": [
            "Skill 1",
            "Skill 2"
        ],
        "education": [
            "Education details"
        ],
        "experience": [
            "Experience details"
        ],
        "projects": [
            "Project details"
        ],
        "certifications": [
            "Certification details"
        ]
    }}

    Ensure that:
    - All JSON keys are present.
    - All values follow the specified data types.
    - All strings are properly escaped.
    - The output is valid JSON and can be parsed using Python's json.loads().

    USER INFORMATION:

    {json.dumps(user_data, indent=2, ensure_ascii=False)}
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