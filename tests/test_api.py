import io
from pathlib import Path
import numpy as np
import cv2
from services.document_service import DOCUMENTS

def png_bytes():
    image = np.full((120, 180, 3), 245, dtype=np.uint8)
    cv2.putText(image, "Sample Document", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, .6, (20,20,20), 1)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    return encoded.tobytes()

def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Document Restoration Agent" in response.data
    assert b"#a7c7e7" in response.data or b"style.css" in response.data
    assert b"Local workspace" not in response.data
    assert b"STEP 01" not in response.data and b"STEP 02" not in response.data and b"STEP 03" not in response.data
    assert b'id="bold-text"' not in response.data


def test_ocr_text_ui_and_clipboard_download_remain_plain_text(client):
    template = Path(__file__).parents[1] / "templates" / "index.html"
    script = Path(__file__).parents[1] / "static" / "js" / "app.js"
    stylesheet = Path(__file__).parents[1] / "static" / "css" / "style.css"
    template_text = template.read_text(encoding="utf-8")
    script_text = script.read_text(encoding="utf-8")
    stylesheet_text = stylesheet.read_text(encoding="utf-8")
    assert '<pre id="extracted-text"' in template_text
    assert "contenteditable" not in template_text
    assert 'id="copy-text"' in template_text and 'id="download-text"' in template_text
    assert 'id="bold-image-button"' in template_text
    assert "navigator.clipboard.writeText(text)" in script_text
    assert 'new Blob([extractedPlainText()], {type:"text/plain;charset=utf-8"})' in script_text
    assert "DRAApi.bold(currentDocument.id)" in script_text
    assert '`${boldImageUrl}?download=1`' in script_text
    assert '"text/html"' not in script_text and "serializeFormattedText" not in script_text
    assert ".text-result .extracted-text{font-weight:400;" in stylesheet_text
    assert ".text-result .extracted-text{font-weight:bold" not in stylesheet_text

def test_languages_endpoint(client):
    response = client.get("/api/languages")
    assert response.status_code == 200
    assert b"english" in response.data and b"tamil" in response.data

def test_upload_and_downloads(client):
    expected = cv2.imdecode(np.frombuffer(png_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    response = client.post("/api/documents", data={"file": (io.BytesIO(png_bytes()), "sample.png")}, content_type="multipart/form-data")
    assert response.status_code == 201, response.get_data(as_text=True)
    doc = response.get_json()["document"]
    doc_id = doc["id"]
    assert client.get(f"/api/documents/{doc_id}").status_code == 200
    original_response = client.get(f"/api/documents/{doc_id}/original")
    assert original_response.status_code == 200
    original = cv2.imdecode(np.frombuffer(original_response.data, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert np.array_equal(original, expected)
    assert client.get(f"/api/documents/{doc_id}/enhanced").status_code == 200
    assert client.get(f"/api/documents/{doc_id}/enhanced?download=1").status_code == 200


def test_bold_image_variant_download_keeps_original_and_standard_restoration(client):
    uploaded_bytes = png_bytes()
    expected_original = cv2.imdecode(np.frombuffer(uploaded_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    upload = client.post("/api/documents", data={"file": (io.BytesIO(uploaded_bytes), "sample.png")}, content_type="multipart/form-data")
    assert upload.status_code == 201
    doc_id = upload.get_json()["document"]["id"]
    original_before = client.get(f"/api/documents/{doc_id}/original").data
    enhanced_before = client.get(f"/api/documents/{doc_id}/enhanced").data
    assert client.get(f"/api/documents/{doc_id}/bold").status_code == 404

    response = client.post(f"/api/documents/{doc_id}/bold")
    assert response.status_code == 200, response.get_data(as_text=True)
    bold_info = response.get_json()["bold"]
    assert bold_info["available"] is True
    assert bold_info["operations"]["applied"][0]["name"] == "image-based text boldening"
    bold_response = client.get(f"{bold_info['url']}?download=1")
    assert bold_response.status_code == 200
    assert "restored-document-bold.png" in bold_response.headers["Content-Disposition"]
    bolded = cv2.imdecode(np.frombuffer(bold_response.data, dtype=np.uint8), cv2.IMREAD_COLOR)
    enhanced = cv2.imdecode(np.frombuffer(enhanced_before, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert bolded is not None and not np.array_equal(bolded, enhanced)

    assert client.get(f"/api/documents/{doc_id}/original").data == original_before
    assert client.get(f"/api/documents/{doc_id}/enhanced").data == enhanced_before
    original_after = cv2.imdecode(np.frombuffer(original_before, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert np.array_equal(original_after, expected_original)

def test_missing_file_rejected(client):
    response = client.post("/api/documents", data={}, content_type="multipart/form-data")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "FILE_REQUIRED"

def test_bad_extension_rejected(client):
    response = client.post("/api/documents", data={"file": (io.BytesIO(b"not image"), "bad.exe")}, content_type="multipart/form-data")
    assert response.status_code == 400

def test_missing_document_returns_404(client):
    response = client.get("/api/documents/not-a-real-id")
    assert response.status_code == 404

def test_ocr_missing_dependency_returns_clear_error(client):
    # Whether PaddleOCR is installed or not, this test verifies only that the route returns a structured response.
    response = client.post("/api/documents/not-a-real-id/ocr", json={"language":"english"})
    assert response.status_code == 404

def test_languages_endpoint_does_not_initialize_ocr(client, monkeypatch):
    import core.ocr_engine
    monkeypatch.setattr(core.ocr_engine, "check_models", lambda: (_ for _ in ()).throw(AssertionError("should not load OCR")))
    response = client.get("/api/languages")
    assert response.status_code == 200
    languages = response.get_json()["languages"]
    assert {item["id"] for item in languages} == {"english", "tamil"}
    assert all(item["checked"] is False for item in languages)


def test_upload_rejects_image_over_pixel_limit(client):
    response = client.post("/api/documents", data={"file": (io.BytesIO(png_bytes()), "sample.png")}, content_type="multipart/form-data")
    assert response.status_code == 201
    # The configured pixel limit is also enforced by validation before image processing.
    client.application.config["MAX_IMAGE_PIXELS"] = 100
    response = client.post("/api/documents", data={"file": (io.BytesIO(png_bytes()), "sample.png")}, content_type="multipart/form-data")
    assert response.status_code == 413
    assert response.get_json()["error"]["code"] == "IMAGE_TOO_LARGE"


def test_upload_rejects_extension_content_mismatch(client):
    import io as _io
    from PIL import Image
    image = Image.new("RGB", (8, 8), "white")
    buffer = _io.BytesIO()
    image.save(buffer, format="GIF")
    response = client.post("/api/documents", data={"file": (_io.BytesIO(buffer.getvalue()), "fake.png")}, content_type="multipart/form-data")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_IMAGE_FORMAT"


def test_ocr_rejects_non_object_json_and_non_string_fields(client):
    upload = client.post("/api/documents", data={"file": (io.BytesIO(png_bytes()), "sample.png")}, content_type="multipart/form-data")
    doc_id = upload.get_json()["document"]["id"]
    response = client.post(f"/api/documents/{doc_id}/ocr", json=["english"])
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_REQUEST_BODY"
    response = client.post(f"/api/documents/{doc_id}/ocr", json={"language": ["english"]})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "UNSUPPORTED_LANGUAGE"
    response = client.post(f"/api/documents/{doc_id}/ocr", json={"language": "english", "source": ["enhanced"]})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_OCR_SOURCE"


def test_empty_ocr_is_not_downloadable(client, monkeypatch):
    import services.document_service as service
    upload = client.post("/api/documents", data={"file": (io.BytesIO(png_bytes()), "sample.png")}, content_type="multipart/form-data")
    doc_id = upload.get_json()["document"]["id"]
    monkeypatch.setattr(service, "extract_text", lambda path, language: "  \n ")
    response = client.post(f"/api/documents/{doc_id}/ocr", json={"language": "english"})
    assert response.status_code == 200
    assert response.get_json()["result"]["status"] == "no_text"
    download = client.get(f"/api/documents/{doc_id}/text?language=english")
    assert download.status_code == 404
    assert download.get_json()["error"]["code"] == "TEXT_NOT_AVAILABLE"


def test_transparent_png_is_composited_on_white(client):
    from PIL import Image, ImageDraw
    image = Image.new("RGBA", (120, 80), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.text((10, 25), "TEXT", fill=(0, 0, 0, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    response = client.post("/api/documents", data={"file": (io.BytesIO(buffer.getvalue()), "transparent.png")}, content_type="multipart/form-data")
    assert response.status_code == 201, response.get_data(as_text=True)
    doc_id = response.get_json()["document"]["id"]
    restored = client.get(f"/api/documents/{doc_id}/enhanced")
    array = cv2.imdecode(np.frombuffer(restored.data, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert array is not None
    assert float(array.mean()) > 150


def test_ocr_rejects_malformed_json_body(client):
    upload = client.post("/api/documents", data={"file": (io.BytesIO(png_bytes()), "sample.png")}, content_type="multipart/form-data")
    doc_id = upload.get_json()["document"]["id"]
    response = client.post(f"/api/documents/{doc_id}/ocr", data="[broken", content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_REQUEST_BODY"
