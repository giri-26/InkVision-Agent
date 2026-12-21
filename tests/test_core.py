import cv2
import numpy as np
from core.quality_analyzer import BLUR_THRESHOLD, NOISE_THRESHOLD, analyze_quality
from core.restoration_engine import restore_image, bold_text_image
from core.text_processor import clean_recognized_text

def test_quality_analysis_returns_metrics():
    image = np.full((120, 160, 3), 240, dtype=np.uint8)
    result = analyze_quality(image)
    assert "blur_score" in result
    assert "issues" in result
    assert isinstance(result["issues"], list)


def test_quality_analysis_keeps_clean_text_out_of_blur_warning():
    image = np.full((360, 540, 3), 225, dtype=np.uint8)
    cv2.putText(image, "ARCHIVE 1987 - RECORD 2048", (24, 190),
                cv2.FONT_HERSHEY_SIMPLEX, 1.15, (145, 145, 145), 3, cv2.LINE_AA)
    result = analyze_quality(image)
    assert result["blur_score"] >= BLUR_THRESHOLD
    assert "Possible blur or weak edges" not in result["issues"]

def test_restore_image_returns_image_and_operations():
    image = np.full((120, 160, 3), 240, dtype=np.uint8)
    quality = analyze_quality(image)
    restored, operations = restore_image(image, quality)
    assert restored.shape == image.shape
    assert "applied" in operations and "skipped" in operations

def test_text_cleanup_is_conservative():
    assert clean_recognized_text(" hello  \r\n\r\n\r\nworld ") == "hello\n\nworld"
    assert clean_recognized_text(None) == ""


def test_low_contrast_color_image_preserves_color():
    # A low-contrast color image should remain a 3-channel color image after CLAHE.
    image = np.zeros((100, 140, 3), dtype=np.uint8)
    image[:, :] = (105, 125, 145)  # BGR, intentionally colored
    quality = {"noise_score": 0, "contrast": 10, "blur_score": 200}
    restored, operations = restore_image(image, quality)
    assert restored.ndim == 3 and restored.shape[2] == 3
    assert "noise-aware CLAHE contrast enhancement" in [item["name"] for item in operations["applied"]]
    # The channels should not all collapse to equal grayscale values.
    means = restored.mean(axis=(0, 1))
    assert max(means) - min(means) > 5


def test_blurry_document_gets_controlled_sharpening_and_text_enhancement():
    image = np.full((360, 540, 3), 225, dtype=np.uint8)
    cv2.putText(image, "ARCHIVE 1987 - RECORD 2048", (24, 190),
                cv2.FONT_HERSHEY_SIMPLEX, 1.15, (145, 145, 145), 3, cv2.LINE_AA)
    image = cv2.GaussianBlur(image, (0, 0), 1.8)

    before = analyze_quality(image)
    restored, operations = restore_image(image, before)
    after = analyze_quality(restored)
    applied_names = [item["name"] for item in operations["applied"]]

    assert before["blur_score"] < BLUR_THRESHOLD
    assert "controlled edge sharpening" in applied_names
    assert "noise-aware CLAHE contrast enhancement" in applied_names
    assert after["blur_score"] > before["blur_score"]
    assert after["contrast"] > before["contrast"]


def test_noisy_blurred_text_is_denoised_before_sharpening():
    image = np.full((360, 540, 3), 225, dtype=np.uint8)
    cv2.putText(image, "ARCHIVE 1987 - RECORD 2048", (24, 190),
                cv2.FONT_HERSHEY_SIMPLEX, 1.15, (145, 145, 145), 3, cv2.LINE_AA)
    image = cv2.GaussianBlur(image, (0, 0), 1.4)
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 18, image.shape).astype(np.float32)
    image = np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    before = analyze_quality(image)
    restored, operations = restore_image(image, before)
    after = analyze_quality(restored)
    applied_names = [item["name"] for item in operations["applied"]]

    assert before["blur_score"] < BLUR_THRESHOLD
    assert before["noise_score"] > NOISE_THRESHOLD
    assert "adaptive color-aware denoising" in applied_names
    assert "controlled edge sharpening" in applied_names
    assert "automatic text-clarity enhancement" in applied_names
    assert after["noise_score"] < before["noise_score"]


def _document_sample(ink=30, blur=0.0, noise=0.0, color=False):
    image = np.full((500, 800, 3), 245, dtype=np.uint8)
    cv2.putText(image, "DOCUMENT ARCHIVE 1987", (35, 130),
                cv2.FONT_HERSHEY_SIMPLEX, 1.25, (ink, ink, ink), 2, cv2.LINE_AA)
    cv2.putText(image, "Reference number 12345", (35, 230),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, (ink, ink, ink), 2, cv2.LINE_AA)
    cv2.putText(image, "Preserve small print", (35, 330),
                cv2.FONT_HERSHEY_SIMPLEX, .9, (ink, ink, ink), 2, cv2.LINE_AA)
    if color:
        cv2.putText(image, "BLUE INK SAMPLE", (35, 420),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (185, 70, 30), 2, cv2.LINE_AA)
    if blur:
        image = cv2.GaussianBlur(image, (0, 0), blur)
    if noise:
        rng = np.random.default_rng(77)
        image = np.clip(image.astype(np.float32) + rng.normal(0, noise, image.shape), 0, 255).astype(np.uint8)
    return image


def test_text_clarity_metric_separates_clean_and_faded_print():
    clean = analyze_quality(_document_sample())
    faded = analyze_quality(_document_sample(ink=176))
    assert clean["text_clarity"] is not None
    assert faded["text_clarity"] is not None
    assert clean["text_clarity"] > faded["text_clarity"]
    assert "Weak or difficult-to-distinguish text" in faded["issues"]


def test_clean_text_skips_automatic_strengthening_and_preserves_source():
    image = _document_sample()
    original = image.copy()
    restored, operations = restore_image(image, analyze_quality(image))
    applied_names = [item["name"] for item in operations["applied"]]
    skipped_names = [item["name"] for item in operations["skipped"]]
    assert "automatic text-clarity enhancement" not in applied_names
    assert "automatic text-clarity enhancement" in skipped_names
    assert np.array_equal(image, original)
    assert float(np.mean(cv2.absdiff(image, restored))) < 2.0


def test_faded_blurry_text_is_reinforced_without_mutating_input():
    image = _document_sample(ink=176, blur=1.2)
    original = image.copy()
    before = analyze_quality(image)
    restored, operations = restore_image(image, before)
    after = analyze_quality(restored)
    applied_names = [item["name"] for item in operations["applied"]]
    original_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)[75:145, 25:450]
    restored_gray = cv2.cvtColor(restored, cv2.COLOR_BGR2GRAY)[75:145, 25:450]
    ink_pixels = original_gray < 230
    assert before["text_clarity"] < 72
    assert "automatic text-clarity enhancement" in applied_names
    assert np.percentile(restored_gray[ink_pixels], 25) < np.percentile(original_gray[ink_pixels], 25)
    assert after["text_clarity"] > before["text_clarity"]
    assert np.array_equal(image, original)


def test_faded_text_without_blur_gets_targeted_strengthening():
    image = _document_sample(ink=188)
    before = analyze_quality(image)
    restored, operations = restore_image(image, before)
    applied_names = [item["name"] for item in operations["applied"]]
    original_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)[75:145, 25:450]
    restored_gray = cv2.cvtColor(restored, cv2.COLOR_BGR2GRAY)[75:145, 25:450]
    ink_pixels = original_gray < 235
    assert before["text_clarity"] < 72
    assert "automatic text-clarity enhancement" in applied_names
    assert np.percentile(restored_gray[ink_pixels], 25) < np.percentile(original_gray[ink_pixels], 25)


def test_high_noise_document_gets_conditional_denoising_and_text_strength():
    image = _document_sample(ink=160, blur=.5, noise=36)
    before = analyze_quality(image)
    restored, operations = restore_image(image, before)
    applied_names = [item["name"] for item in operations["applied"]]
    after = analyze_quality(restored)
    assert before["noise_score"] > NOISE_THRESHOLD * 1.5
    assert "adaptive color-aware denoising" in applied_names
    assert "automatic text-clarity enhancement" in applied_names
    assert after["noise_score"] < before["noise_score"]


def test_color_document_retains_chroma_after_luminance_enhancement():
    image = _document_sample(ink=188, color=True)
    restored, operations = restore_image(image, analyze_quality(image))
    before_lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.int16)
    after_lab = cv2.cvtColor(restored, cv2.COLOR_BGR2LAB).astype(np.int16)
    chroma_delta = np.abs(before_lab[:, :, 1:] - after_lab[:, :, 1:])
    applied_names = [item["name"] for item in operations["applied"]]
    assert "noise-aware CLAHE contrast enhancement" in applied_names
    assert "automatic text-clarity enhancement" in applied_names
    assert float(chroma_delta.mean()) < 2.0
    assert float(np.ptp(restored[400:440, 30:300].mean(axis=(0, 1)))) > 10.0


def test_manual_bold_image_strengthens_text_and_preserves_original_and_color():
    image = _document_sample(ink=188, color=True)
    original = image.copy()
    bolded, operations = bold_text_image(image)
    original_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)[75:145, 25:450]
    bolded_gray = cv2.cvtColor(bolded, cv2.COLOR_BGR2GRAY)[75:145, 25:450]
    ink_pixels = original_gray < 235
    before_lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.int16)
    after_lab = cv2.cvtColor(bolded, cv2.COLOR_BGR2LAB).astype(np.int16)
    chroma_delta = np.abs(before_lab[:, :, 1:] - after_lab[:, :, 1:])

    assert operations["applied"][0]["name"] == "image-based text boldening"
    assert np.percentile(bolded_gray[ink_pixels], 25) < np.percentile(original_gray[ink_pixels], 25)
    assert float(chroma_delta.mean()) < 2.0
    assert np.array_equal(image, original)


def test_manual_bold_image_skips_blank_pages_without_changing_them():
    image = np.full((120, 160, 3), 245, dtype=np.uint8)
    original = image.copy()
    bolded, operations = bold_text_image(image)
    assert not operations["applied"]
    assert operations["skipped"][0]["name"] == "image-based text boldening"
    assert np.array_equal(bolded, original)


def test_manual_bold_expands_strokes_symmetrically_and_visibly():
    image = np.full((120, 120, 3), 250, dtype=np.uint8)
    cv2.rectangle(image, (58, 24), (61, 96), (180, 180, 180), thickness=-1)
    original = image.copy()

    bolded, operations = bold_text_image(image)
    before = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
    after = cv2.cvtColor(bolded, cv2.COLOR_BGR2GRAY)
    left_change = int(before[60, 57]) - int(after[60, 57])
    right_change = int(before[60, 62]) - int(after[60, 62])

    assert operations["applied"]
    assert left_change > 10
    assert right_change > 10
    assert abs(left_change - right_change) <= 2
    assert np.array_equal(image, original)


def test_manual_bold_does_not_thicken_long_horizontal_rules():
    image = np.full((140, 220, 3), 250, dtype=np.uint8)
    cv2.putText(image, "Record", (20, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 80, 80), 1, cv2.LINE_AA)
    cv2.line(image, (10, 110), (210, 110), (130, 130, 130), 1)

    bolded, operations = bold_text_image(image)

    assert operations["applied"]
    assert np.array_equal(bolded[110, 15:206], image[110, 15:206])
