from functools import lru_cache
from pathlib import Path

class OCRUnavailableError(RuntimeError):
    pass


def _initialization_error(exc, context=""):
    detail = f"{type(exc).__name__}: {exc}"
    prefix = f"{context}: " if context else ""
    return OCRUnavailableError(
        f"{prefix}OCR models could not be initialized ({detail}). "
        "Check PaddleOCR/PaddlePaddle compatibility and model availability."
    )

@lru_cache(maxsize=2)
def _load_engine(language):
    if language not in {"english", "tamil"}:
        raise ValueError("Language must be 'english' or 'tamil'.")
    try:
        from paddleocr import PaddleOCR
    except Exception as exc:
        raise OCRUnavailableError(
            "PaddleOCR is not installed. Install the optional OCR dependencies from requirements-ocr.txt."
        ) from exc

    lang = {"english": "en", "tamil": "ta"}[language]
    try:
        # PaddleOCR 3.x uses predict(); keep orientation/unwarping options explicit.
        return PaddleOCR(
            lang=lang,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
    except TypeError as exc:
        # Compatibility fallback for PaddleOCR 2.x.
        # Do not mask unrelated TypeErrors raised while loading models.
        if "unexpected keyword argument" not in str(exc) and "keyword arguments" not in str(exc):
            raise _initialization_error(exc) from exc
        try:
            return PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)
        except Exception as fallback_exc:
            raise _initialization_error(fallback_exc, "PaddleOCR 2.x fallback failed") from fallback_exc
    except Exception as exc:
        raise _initialization_error(exc) from exc

def check_models():
    result = {}
    for language in ("english", "tamil"):
        try:
            _load_engine(language)
            result[language] = {"available": True, "message": "OCR engine initialized"}
        except Exception as exc:
            result[language] = {"available": False, "message": str(exc)}
    return result

def _texts_from_new_result(item):
    data = getattr(item, "json", None)
    if callable(data):
        data = data()
    if data is None and isinstance(item, dict):
        data = item
    if not isinstance(data, dict):
        return []
    data = data.get("res", data)
    texts = data.get("rec_texts", [])
    if isinstance(texts, (list, tuple)):
        return [str(text) for text in texts if text]
    return []

def extract_text(image_path, language):
    if language not in {"english", "tamil"}:
        raise ValueError("Language must be 'english' or 'tamil'.")
    engine = _load_engine(language)
    try:
        if hasattr(engine, "predict"):
            result = engine.predict(input=str(Path(image_path)))
            pieces = []
            for item in result or []:
                pieces.extend(_texts_from_new_result(item))
            return "\n".join(pieces)

        # Legacy PaddleOCR 2.x API.
        result = engine.ocr(str(Path(image_path)), cls=True)
    except OCRUnavailableError:
        raise
    except Exception as exc:
        raise OCRUnavailableError(
            "OCR processing failed. Check that the selected language model is available and the image is readable."
        ) from exc

    pieces = []
    if result:
        for page in result:
            if not page:
                continue
            for item in page:
                try:
                    text = item[1][0]
                    if text:
                        pieces.append(str(text))
                except (IndexError, TypeError):
                    continue
    return "\n".join(pieces)
