# Document Restoration Agent

A local Flask application for inspecting and restoring document scans, then extracting English or Tamil text with PaddleOCR when its runtime and language models are available.

## Features

- Responsive blue, white, and black interface for image upload and quality review.
- Upload validation, pixel limits, EXIF orientation handling, and safe local storage.
- Heuristic analysis of blur, contrast, brightness, noise, and likely text clarity.
- Conditional restoration with color-aware denoising, luminance contrast adjustment, controlled sharpening, and automatic reinforcement of faint text strokes.
- Original and restored previews, downloads, quality comparisons, and a list of applied or skipped operations.
- Optional **Bold text** control in restoration results. It creates a separate, visibly strengthened image variant; the preview and download switch together, and the standard restored image remains available with **Use standard image**.
- English and Tamil OCR integration, with plain-text results that can be copied or downloaded as UTF-8.
- Automated API and image-processing regression tests.

## Automatic text-clarity enhancement

Restoration decisions depend on the estimated noise, edge detail, local ink contrast, and likely document-stroke coverage. A clean text sample skips the extra text-strength pass. When likely text is weak or a scan is especially noisy, the app denoises first and then uses an adaptive-threshold mask with a small morphological cleanup to target faint ink. The adjustment is capped and applied to luminance, which helps preserve document colours and small details. The uploaded original remains unchanged and is available separately.

These scores are image-processing heuristics. They are not OCR confidence values and cannot guarantee that every character will become legible. Review the before-and-after images and the operations listed for each upload.

## Bold text image option

After restoration, select **Bold text** to create a separate variant for faint or weak characters. The app uses an adaptive-threshold text mask, excludes long horizontal rules, expands strokes symmetrically by one pixel, and applies capped luminance darkening. This avoids the one-sided shadow effect and helps preserve colours. It skips images where no likely text is found. The original upload and standard restored image are never overwritten. The download link follows the selected preview, so downloading while the bold variant is active saves that variant. Select **Use standard image** to switch both back.

The operation is intentionally restrained, but closely spaced strokes or very thin character gaps may become less distinct. Compare both variants before choosing one for archival use.

## Requirements

- Python 3.10 or newer (Python 3.12 recommended).
- OCR is optional; upload, restoration, and quality comparison work without PaddleOCR.

## Run locally on Windows

Open PowerShell in this project folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>.

If PowerShell blocks activation, use Command Prompt:

```bat
.venv\Scripts\activate.bat
```

## Enable OCR

Install the optional OCR packages in the same environment:

```powershell
python -m pip install -r requirements-ocr.txt
```

The optional requirements use CPU PaddlePaddle and PaddleOCR 3.x. The first OCR request may download detection and language-recognition models. If model hosts are unreachable, the app returns a model-unavailable error. English and Tamil OCR were exercised with known sample images in the development environment; results on other documents depend on image quality, language, layout, and model availability.

### Troubleshoot OCR initialization

Install OCR packages in the same virtual environment used to start Flask, then check that PaddlePaddle imports:

```powershell
python -c "import sys; print(sys.executable); import paddle; print(paddle.__version__)"
python -m pip check
```

The first OCR request needs access to download its language models. If initialization still fails, the error shown by the app includes the underlying Python exception so you can identify a missing DLL, blocked model download, or package incompatibility.

Check the environment and run automated tests:

```powershell
python -m pip check
python -m pytest -v
```

## Workflow

Upload a document, review its quality indicators and the original/restored comparison, and inspect the operations applied. Choose English or Tamil for OCR, then copy or download the extracted plain text.

## API

- `GET /api/languages`
- `POST /api/documents` — multipart field `file`
- `GET /api/documents/<id>`
- `GET /api/documents/<id>/original`
- `GET /api/documents/<id>/enhanced`
- `POST /api/documents/<id>/bold` — create or retrieve the separate bold-text image variant
- `GET /api/documents/<id>/bold` — return the bold variant (`?download=1` to download it)
- `POST /api/documents/<id>/ocr` — JSON `{"language":"english","source":"enhanced"}`
- `GET /api/documents/<id>/text`

## Limitations

- Quality metrics and restoration rules are heuristic; inspect the output for halos, merged strokes, or small-detail loss.
- OCR requires compatible PaddleOCR/PaddlePaddle packages and downloadable or locally available model files.
- TIFF previews vary by browser; the original file can still be downloaded.
- Uploaded and processed files remain on disk until manually removed. Document records are held in memory and are lost when the server restarts.
- This is a local development application. Authentication, retention cleanup, and public deployment hardening are not included.
