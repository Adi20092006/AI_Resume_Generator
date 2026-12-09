# ResumeIQ: AI Resume Builder (Flask + Ollama + ReportLab)

## Run
    ollama pull llama3.2
    ollama serve                      # if it is not already running
    pip install -r requirements.txt
    python app.py                     # open http://127.0.0.1:5000

Optional env vars: OLLAMA_BASE (default http://localhost:11434), OLLAMA_MODEL (llama3.2),
OLLAMA_TIMEOUT (seconds per AI call, default 100), FLASK_DEBUG=1.

## Test
    python -m unittest discover -s tests -v

## Layout
    app.py                  Flask routes only
    resume/docmodel.py      form data -> structured resume, keyword aliases
    resume/validation.py    server-side input checks
    resume/ollama_client.py Ollama calls + typed errors (not running / model missing / timeout / bad JSON)
    resume/prompts.py       one focused prompt per task
    resume/grounding.py     removes skills, numbers and claims the user never gave
    resume/ats.py           estimated ATS score (deterministic)
    resume/templates.py     the 5 templates (shared by PDF and live preview)
    resume/pdf.py           searchable single-column PDF writer
    templates/              index.htm (landing), builder.htm (dashboard)
    static/css, static/js   styles and scripts
    tests/                  PDF text extraction, grounding, ATS, API tests

Optional: put Calibri/Carlito/Arial or Times TTF files in a `fonts/` folder to pin the PDF fonts.
