# Document Restoration Agent — Project Status

## Current state

The local Flask application supports document upload, quality analysis, conditional restoration, image comparison/download, and English/Tamil OCR when PaddleOCR and its models are available. The restoration results now include an optional bold-text image variant with a download that follows the active preview.

## Implemented

- Removed the top-right Local Workspace badge and its styling. The header aligns the brand at the left.
- Removed visible workflow step numbers while retaining concise section headings and labels.
- Added a text-clarity heuristic based on adaptive-threshold stroke coverage, local ink/background contrast, edge detail, and estimated noise.
- Added conditional automatic text-clarity enhancement for weak text or noisy scans. Denoising runs first; a 2×2 morphology opening cleans the selection mask; capped darkening is applied selectively in luminance.
- Reduced unsharp-mask strength and kept text adjustment selective to limit halos, thick strokes, and background amplification.
- Reported automatic text-clarity operations in restoration results.
- Added a **Bold text** control in restoration results. It creates a separate variant using an adaptive text mask, symmetric one-pixel stroke expansion, and capped luminance darkening. Long horizontal rules are excluded to avoid thickening separators. It does not overwrite the original or standard restored image, and skips images with no likely text.
- Bound the result preview and image download to the same selected variant. **Use standard image** switches both back to the ordinary restored output.
- Kept OCR output normal-weight and non-editable. Copy and UTF-8 `.txt` download use plain text while preserving OCR line breaks.
- Updated README with the bold variant behavior, API endpoints, and limitations.
- Added regression coverage for synthetic clean, blurry, faded, and noisy scans; colour/chroma retention; input immutability; plain-text OCR; and bold image variant behavior.

## Verification

- Automated tests: **35 passed in 6.08 seconds** (`python -m pytest -q -p no:cacheprovider --basetemp=...pytest-ocr-diagnostics-20261218`). This includes regressions for symmetric stroke expansion, keeping long rules unchanged, and preserving PaddleOCR initialization causes.
- JavaScript syntax checks: `node --check static/js/app.js` and `node --check static/js/api.js` passed.
- Synthetic restoration coverage: clean text skipped automatic text strengthening; blurry and faded samples increased estimated clarity; the high-noise sample activated denoising and automatic text-clarity enhancement. A colour-document regression retained mean LAB chroma difference below 2.
- Live browser: uploaded a faded document, restored it, activated **Bold text**, switched back to the standard image, and reactivated the bold variant. The preview, label, and download link followed the selected variant.
- Bold algorithm verification on the document image already in the D: project changed 4.90% of pixels (mean absolute pixel delta 1.342) while preserving LAB chroma (mean delta 0.0022). The API regression confirms the bold download differs from the standard image while the original and standard enhanced outputs remain intact.
- OCR initialization errors now include the underlying exception detail. The legacy PaddleOCR constructor fallback runs only when the installed version rejects the 3.x constructor keywords.
- Existing restoration workflow and OCR regressions passed within the same 33-test suite. Prior live checks on sample images exercised PaddleOCR English extraction, clipboard copy, and UTF-8 text download with line breaks.

## Modified files

- `templates/index.html`
- `static/css/style.css`
- `static/js/app.js`
- `static/js/api.js`
- `core/quality_analyzer.py`
- `core/restoration_engine.py`
- `services/storage.py`
- `services/document_service.py`
- `routes/api_routes.py`
- `tests/test_core.py`
- `tests/test_api.py`
- `README.md`
- `PROJECT_STATUS.md`

## Remaining limitations

- Image-quality metrics are heuristics, not OCR confidence values. Real-world scans should still be reviewed for halos, merged strokes, small-detail loss, or unintended darkening.
- The bold variant expands selected strokes by one pixel. Closely spaced characters or very thin gaps can become less distinct; users can switch back to the standard restored result.
- No image-processing method can recover characters absent from the source. Severe motion blur, clipped text, stains, folds, and unusual layouts can still reduce OCR accuracy.
- OCR requires compatible PaddleOCR/PaddlePaddle packages and available language models. Results vary with scan quality and layout.
- Uploads and restored images remain on disk until manually removed; document records are held in memory and reset when the server restarts.
- The application remains intended for local development rather than public deployment.
