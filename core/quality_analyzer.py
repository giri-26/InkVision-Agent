import cv2
import numpy as np

BLUR_THRESHOLD = 55.0
NOISE_THRESHOLD = 5.0
TEXT_CLARITY_THRESHOLD = 72.0


def _text_metrics(gray, blur_score, noise_score):
    """Estimate whether document-like strokes are present and how strong they look."""
    height, width = gray.shape[:2]
    smallest_side = min(height, width)
    if smallest_side < 3:
        return None, 0.0

    # Keep the probe bounded on large scans; this is for conditional routing,
    # not a character recognition or OCR confidence score.
    scale = min(1.0, 1400.0 / max(height, width))
    if scale < 1.0:
        probe = cv2.resize(
            gray,
            (max(3, round(width * scale)), max(3, round(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        probe = gray

    probe_min_side = min(probe.shape[:2])
    block_size = min(35, probe_min_side if probe_min_side % 2 else probe_min_side - 1)
    if block_size < 3:
        return None, 0.0

    adaptive_ink = cv2.adaptiveThreshold(
        probe, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV,
        block_size, 4,
    )
    # Opening is used only to estimate plausible stroke coverage; it never
    # changes the uploaded pixels or the restored image.
    opened_ink = cv2.morphologyEx(
        adaptive_ink,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)),
    )
    ink_ratio = float(np.count_nonzero(opened_ink)) / float(opened_ink.size)
    if ink_ratio < 0.0001 or ink_ratio > 0.35:
        return None, round(ink_ratio, 5)

    local_background = cv2.GaussianBlur(probe, (0, 0), sigmaX=7.0).astype(np.float32)
    darkness = local_background - probe.astype(np.float32)
    ink_strength = darkness[opened_ink > 0]
    if ink_strength.size == 0:
        return None, round(ink_ratio, 5)

    # Combine local ink/background separation with an edge-detail indicator.
    # Noise lowers the score so grain cannot be mistaken for readable strokes.
    local_contrast = float(np.percentile(ink_strength, 75))
    contrast_component = float(np.clip(local_contrast * 1.1, 0.0, 100.0))
    edge_component = float(np.clip(blur_score / 1.5, 0.0, 100.0))
    noise_penalty = min(30.0, max(0.0, noise_score) * 3.0)
    clarity = np.clip(
        0.65 * contrast_component + 0.35 * edge_component - noise_penalty,
        0.0,
        100.0,
    )
    return round(float(clarity), 2), round(ink_ratio, 5)


def analyze_quality(image):
    """Return heuristic image-quality indicators, including a text-clarity estimate."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        raise ValueError("A valid image array is required.")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    if gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Image data must be an 8-bit grayscale or BGR array.")

    contrast = float(gray.std())
    brightness = float(gray.mean())
    local_median = cv2.medianBlur(gray, 3)
    residual = np.abs(gray.astype(np.float32) - local_median.astype(np.float32))
    # The median residual is less affected by real text edges than an average
    # high-pass score, so edge detail is less likely to be mislabeled as noise.
    noise_score = float(np.median(residual))
    # A fixed median filter keeps the blur score comparable before and after
    # restoration while suppressing grain that would otherwise look like detail.
    blur_probe = cv2.medianBlur(gray, 7)
    blur_score = float(cv2.Laplacian(blur_probe, cv2.CV_64F).var())
    text_clarity, text_ink_ratio = _text_metrics(gray, blur_score, noise_score)

    issues = []
    if blur_score < BLUR_THRESHOLD:
        issues.append("Possible blur or weak edges")
    if contrast < 35:
        issues.append("Low contrast")
    if brightness < 65:
        issues.append("Dark image")
    elif brightness > 220:
        issues.append("Very bright image")
    if noise_score > NOISE_THRESHOLD:
        issues.append("Possible image noise")
    if text_clarity is not None and text_clarity < TEXT_CLARITY_THRESHOLD:
        issues.append("Weak or difficult-to-distinguish text")
    return {
        "blur_score": round(blur_score, 2),
        "contrast": round(contrast, 2),
        "brightness": round(brightness, 2),
        "noise_score": round(noise_score, 2),
        "text_clarity": text_clarity,
        "text_ink_ratio": text_ink_ratio,
        "issues": issues,
    }
