import sys
from types import SimpleNamespace

import pytest

from core import ocr_engine


def test_model_initialization_error_exposes_original_cause(monkeypatch):
    class BrokenPaddleOCR:
        def __init__(self, **kwargs):
            raise RuntimeError("model download timed out")

    monkeypatch.setitem(sys.modules, "paddleocr", SimpleNamespace(PaddleOCR=BrokenPaddleOCR))
    ocr_engine._load_engine.cache_clear()
    with pytest.raises(ocr_engine.OCRUnavailableError, match="RuntimeError: model download timed out"):
        ocr_engine._load_engine("english")
    ocr_engine._load_engine.cache_clear()


def test_legacy_constructor_fallback_only_runs_for_keyword_mismatch(monkeypatch):
    calls = []

    class LegacyPaddleOCR:
        def __init__(self, **kwargs):
            calls.append(kwargs)
            if "use_doc_orientation_classify" in kwargs:
                raise TypeError("got an unexpected keyword argument 'use_doc_orientation_classify'")

    monkeypatch.setitem(sys.modules, "paddleocr", SimpleNamespace(PaddleOCR=LegacyPaddleOCR))
    ocr_engine._load_engine.cache_clear()
    engine = ocr_engine._load_engine("english")
    ocr_engine._load_engine.cache_clear()

    assert isinstance(engine, LegacyPaddleOCR)
    assert len(calls) == 2
    assert calls[1] == {"use_angle_cls": True, "lang": "en", "show_log": False}
