import cv2
import numpy as np
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
from core.quality_analyzer import analyze_quality
from core.restoration_engine import restore_image, bold_text_image
from core.ocr_engine import extract_text, OCRUnavailableError
from core.text_processor import clean_recognized_text
from services.errors import AppError
from services.storage import save_upload, processed_path, bold_variant_path

DOCUMENTS = {}

def _read_image(path, max_pixels=40_000_000):
    # Pillow handles EXIF orientation and composites transparent pixels on white
    # so document text in transparent PNGs does not disappear against black.
    try:
        with Image.open(path) as source:
            source = ImageOps.exif_transpose(source)
            if source.width * source.height > max_pixels:
                raise AppError("IMAGE_TOO_LARGE", f"The image exceeds the {max_pixels:,}-pixel processing limit.", 413)
            if "A" in source.getbands() or source.mode == "P" and "transparency" in source.info:
                rgba = source.convert("RGBA")
                background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                source = Image.alpha_composite(background, rgba).convert("RGB")
            else:
                source = source.convert("RGB")
            rgb = np.asarray(source)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError("INVALID_IMAGE", "The uploaded image could not be decoded.", 400) from exc

def create_document(data, original_name, config):
    document_id, original_path, display_name = save_upload(data, original_name, config["UPLOAD_DIR"])
    output_path = None
    try:
        image = _read_image(original_path, config.get("MAX_IMAGE_PIXELS", 40_000_000))
        before = analyze_quality(image)
        enhanced, operations = restore_image(image, before)
        output_path = processed_path(document_id, config["PROCESSED_DIR"])
        encoded_ok, encoded_image = cv2.imencode(".png", enhanced)
        if not encoded_ok:
            raise AppError("RESTORATION_FAILED", "The restored image could not be encoded.", 500)
        output_path.write_bytes(encoded_image.tobytes())
        after = analyze_quality(enhanced)
        record = {
            "id": document_id,
            "filename": display_name,
            "status": "restored",
            "quality_before": before,
            "quality_after": after,
            "operations": operations,
            "ocr": {},
            "urls": {
                "original": f"/api/documents/{document_id}/original",
                "enhanced": f"/api/documents/{document_id}/enhanced",
                "ocr": f"/api/documents/{document_id}/ocr",
                "text": f"/api/documents/{document_id}/text",
            },
        }
        DOCUMENTS[document_id] = {
            "record": record,
            "original_path": str(original_path),
            "enhanced_path": str(output_path),
            "bold_path": None,
            "text": {},
        }
        return record
    except Exception:
        try:
            original_path.unlink(missing_ok=True)
        except Exception:
            pass
        if output_path is not None:
            try:
                output_path.unlink(missing_ok=True)
            except Exception:
                pass
        raise

def get_document(document_id):
    document = DOCUMENTS.get(document_id)
    if not document:
        raise AppError("DOCUMENT_NOT_FOUND", "The document was not found. Upload it again.", 404)
    return document

def apply_bold_variant(document_id, config):
    """Create a downloadable bold-text derivative of the restored image."""
    doc = get_document(document_id)
    existing_path = doc.get("bold_path")
    if existing_path and Path(existing_path).is_file():
        return doc["record"]["bold_variant"]

    restored = cv2.imread(doc["enhanced_path"], cv2.IMREAD_COLOR)
    if restored is None:
        raise AppError("RESTORED_IMAGE_UNAVAILABLE", "The restored image could not be loaded.", 500)
    bolded, operations = bold_text_image(restored)
    if not operations["applied"]:
        raise AppError("TEXT_NOT_DETECTED", "No document text strokes were detected to bold.", 422)

    output_path = bold_variant_path(document_id, config["PROCESSED_DIR"])
    encoded_ok, encoded_image = cv2.imencode(".png", bolded)
    if not encoded_ok:
        raise AppError("BOLD_IMAGE_FAILED", "The bold-text image could not be encoded.", 500)
    try:
        output_path.write_bytes(encoded_image.tobytes())
    except OSError as exc:
        raise AppError("BOLD_IMAGE_FAILED", "The bold-text image could not be saved.", 500) from exc

    result = {
        "available": True,
        "url": f"/api/documents/{document_id}/bold",
        "operations": operations,
    }
    doc["bold_path"] = str(output_path)
    doc["record"]["bold_variant"] = result
    return result

def run_ocr(document_id, language, source="enhanced"):
    if language not in {"english", "tamil"}:
        raise AppError("UNSUPPORTED_LANGUAGE", "Choose English or Tamil.", 400)
    if source not in {"original", "enhanced"}:
        raise AppError("INVALID_OCR_SOURCE", "Source must be original or enhanced.", 400)
    doc = get_document(document_id)
    path = doc["original_path"] if source == "original" else doc["enhanced_path"]
    try:
        text = clean_recognized_text(extract_text(path, language))
    except OCRUnavailableError as exc:
        raise AppError("OCR_MODELS_UNAVAILABLE", str(exc), 503)
    status = "completed" if text.strip() else "no_text"
    doc["text"][language] = text
    doc["record"]["ocr"][language] = {"text": text, "source": source, "status": status}
    return {"document_id": document_id, "language": language, "source": source, "text": text, "status": status}
