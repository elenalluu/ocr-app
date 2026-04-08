"""
app.py — Flask web application for early modern book OCR.
"""

import os
import uuid
import json
import traceback
import threading
from flask import Flask, request, jsonify, render_template, send_file, abort

from ocr import extract_text
from corrections import correct_page
from docx_builder import build_docx
from wordlist import ensure_latin_wordlist

app = Flask(__name__)

TEMP_DIR = "/tmp/ocr-app"
MAX_UPLOAD_MB = 200
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

ALLOWED_LANGUAGES = {"latin", "french", "german", "italian"}
ALLOWED_MODES = {"embedded", "re-ocr"}


def _cleanup_old_files():
    """Remove temp files older than 1 hour."""
    import time
    if not os.path.exists(TEMP_DIR):
        return
    now = time.time()
    for fname in os.listdir(TEMP_DIR):
        fpath = os.path.join(TEMP_DIR, fname)
        try:
            if os.path.isfile(fpath) and now - os.path.getmtime(fpath) > 3600:
                os.remove(fpath)
        except OSError:
            pass


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/process", methods=["POST"])
def process():
    """
    Accept PDF upload + language + mode params.
    Run the OCR pipeline and return JSON with filename, page_count, preview.
    """
    os.makedirs(TEMP_DIR, exist_ok=True)
    _cleanup_old_files()

    # Validate inputs
    if "pdf" not in request.files:
        return jsonify({"error": "No PDF file uploaded."}), 400

    pdf_file = request.files["pdf"]
    if not pdf_file.filename or not pdf_file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "File must be a PDF."}), 400

    language = request.form.get("language", "latin").lower()
    if language not in ALLOWED_LANGUAGES:
        return jsonify({"error": f"Invalid language. Choose from: {', '.join(ALLOWED_LANGUAGES)}"}), 400

    mode = request.form.get("mode", "embedded").lower()
    if mode not in ALLOWED_MODES:
        return jsonify({"error": f"Invalid mode. Choose from: {', '.join(ALLOWED_MODES)}"}), 400

    # Save uploaded PDF
    session_id = uuid.uuid4().hex
    pdf_path = os.path.join(TEMP_DIR, f"{session_id}_input.pdf")
    pdf_file.save(pdf_path)

    try:
        # Step 1: Extract text
        raw_pages = extract_text(pdf_path, language, mode)

        if not raw_pages:
            return jsonify({"error": "No text could be extracted from the PDF."}), 422

        # Step 2: Apply corrections
        corrected_pages = [correct_page(page, language) for page in raw_pages]

        # Step 3: Build Word document
        docx_filename = f"{session_id}_output.docx"
        docx_path = os.path.join(TEMP_DIR, docx_filename)
        build_docx(corrected_pages, docx_path)

        # Step 4: Build preview (first ~500 chars of page 1)
        preview_text = ""
        for page in corrected_pages:
            stripped = page.strip()
            if stripped:
                preview_text = stripped[:500]
                if len(stripped) > 500:
                    preview_text += "…"
                break

        return jsonify({
            "filename": docx_filename,
            "page_count": len(corrected_pages),
            "preview": preview_text,
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"Processing failed: {str(e)}"}), 500

    finally:
        # Clean up uploaded PDF
        try:
            os.remove(pdf_path)
        except OSError:
            pass


@app.route("/download/<filename>")
def download(filename: str):
    """Serve a generated .docx file."""
    # Validate filename: only allow hex session IDs + _output.docx
    import re
    if not re.match(r'^[0-9a-f]{32}_output\.docx$', filename):
        abort(400, "Invalid filename.")

    filepath = os.path.join(TEMP_DIR, filename)
    if not os.path.isfile(filepath):
        abort(404, "File not found. It may have expired.")

    return send_file(
        filepath,
        as_attachment=True,
        download_name="ocr_output.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


if __name__ == "__main__":
    os.makedirs(TEMP_DIR, exist_ok=True)
    # Pre-warm Latin word list in background so it's ready before first request
    threading.Thread(target=ensure_latin_wordlist, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host="0.0.0.0", port=port)
