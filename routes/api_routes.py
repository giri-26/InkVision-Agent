from pathlib import Path
from flask import Blueprint, current_app, jsonify, request, send_file
from services.validation import validate_upload
from services.document_service import create_document, get_document, run_ocr, apply_bold_variant
import importlib.util

api_bp = Blueprint("api", __name__)

@api_bp.get("/languages")
def languages():
    # Never initialize OCR engines or trigger model downloads while the page loads.
    installed = importlib.util.find_spec("paddleocr") is not None
    message = ("PaddleOCR is installed; model availability is checked when OCR is requested."
               if installed else "OCR dependencies are not installed. Install requirements-ocr.txt to enable OCR.")
    return jsonify({"languages": [
        {"id": "english", "label": "English", "model_available": None, "checked": False, "dependency_installed": installed, "message": message},
        {"id": "tamil", "label": "Tamil", "model_available": None, "checked": False, "dependency_installed": installed, "message": message},
    ]})

@api_bp.post("/documents")
def upload_document():
    file_storage = request.files.get("file")
    filename, data = validate_upload(file_storage, current_app.config["ALLOWED_EXTENSIONS"], current_app.config["MAX_UPLOAD_BYTES"], current_app.config.get("MAX_IMAGE_PIXELS", 40_000_000))
    record = create_document(data, filename, current_app.config)
    return jsonify({"status": "success", "document": record}), 201

@api_bp.get("/documents/<document_id>")
def document_record(document_id):
    return jsonify({"status": "success", "document": get_document(document_id)["record"]})

@api_bp.get("/documents/<document_id>/original")
def original_image(document_id):
    doc = get_document(document_id)
    return send_file(doc["original_path"], as_attachment=request.args.get("download") == "1", download_name="original-document" + Path(doc["original_path"]).suffix)

@api_bp.get("/documents/<document_id>/enhanced")
def enhanced_image(document_id):
    doc = get_document(document_id)
    return send_file(doc["enhanced_path"], mimetype="image/png", as_attachment=request.args.get("download") == "1", download_name="restored-document.png")

@api_bp.post("/documents/<document_id>/bold")
def create_bold_image(document_id):
    result = apply_bold_variant(document_id, current_app.config)
    return jsonify({"status": "success", "bold": result})

@api_bp.get("/documents/<document_id>/bold")
def bold_image(document_id):
    doc = get_document(document_id)
    bold_path = doc.get("bold_path")
    if not bold_path or not Path(bold_path).is_file():
        from services.errors import AppError
        raise AppError("BOLD_IMAGE_NOT_AVAILABLE", "Apply Bold text before downloading the bold image.", 404)
    return send_file(bold_path, mimetype="image/png", as_attachment=request.args.get("download") == "1", download_name="restored-document-bold.png")

@api_bp.post("/documents/<document_id>/ocr")
def ocr_document(document_id):
    if request.is_json:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            from services.errors import AppError
            raise AppError("INVALID_REQUEST_BODY", "The JSON body must be an object.", 400)
    else:
        body = request.form
    language = body.get("language", "")
    source = body.get("source", "enhanced")
    if not isinstance(language, str):
        from services.errors import AppError
        raise AppError("UNSUPPORTED_LANGUAGE", "Choose English or Tamil.", 400)
    if not isinstance(source, str):
        from services.errors import AppError
        raise AppError("INVALID_OCR_SOURCE", "Source must be original or enhanced.", 400)
    return jsonify({"status": "success", "result": run_ocr(document_id, language, source)})

@api_bp.get("/documents/<document_id>/text")
def download_text(document_id):
    doc = get_document(document_id)
    language = request.args.get("language", "english")
    if not isinstance(language, str) or language not in doc["text"] or not doc["text"][language].strip():
        from services.errors import AppError
        raise AppError("TEXT_NOT_AVAILABLE", "No extracted text is available to download.", 404)
    from flask import Response
    return Response(doc["text"][language], mimetype="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="document-{language}.txt"'})
