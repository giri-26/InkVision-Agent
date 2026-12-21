import cv2
import numpy as np
from core.quality_analyzer import BLUR_THRESHOLD, NOISE_THRESHOLD, TEXT_CLARITY_THRESHOLD


def _map_lightness(image, operation):
    """Apply an operation to luminance only so source colours are retained."""
    if image.ndim == 3:
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        lightness, channel_a, channel_b = cv2.split(lab)
        lightness = operation(lightness)
        return cv2.cvtColor(cv2.merge((lightness, channel_a, channel_b)), cv2.COLOR_LAB2BGR)
    return operation(image)


def _strengthen_faint_text(lightness, noise_score, clarity_score):
    """Gently deepen weak ink pixels selected by an adaptive-threshold mask."""
    height, width = lightness.shape[:2]
    smallest_side = min(height, width)
    if smallest_side < 3:
        return lightness, False

    block_size = min(35, smallest_side if smallest_side % 2 else smallest_side - 1)
    if block_size < 3:
        return lightness, False
    threshold_offset = float(np.clip(3.0 + max(0.0, noise_score) * 0.1, 3.0, 6.0))
    ink_mask = cv2.adaptiveThreshold(
        lightness, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV, block_size, threshold_offset,
    )

    # Remove isolated threshold specks from the mask only. No morphology is
    # applied to the document pixels, so strokes and punctuation are not erased.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    ink_mask = cv2.morphologyEx(ink_mask, cv2.MORPH_OPEN, kernel)
    ratio = float(np.count_nonzero(ink_mask)) / float(ink_mask.size)
    if ratio < 0.0001 or ratio > 0.35:
        return lightness, False

    background_sigma = float(np.clip(smallest_side / 45.0, 3.0, 9.0))
    local_background = cv2.GaussianBlur(
        lightness, (0, 0), sigmaX=background_sigma
    ).astype(np.float32)
    source = lightness.astype(np.float32)
    local_darkness = local_background - source

    # Only weak-to-medium ink is darkened. Strong cores, light paper and pixels
    # outside the adaptive mask remain unchanged. The shift is capped to avoid
    # heavy strokes and halos.
    eligible = (ink_mask > 0) & (local_darkness > 4.0) & (local_darkness < 88.0)
    if not np.any(eligible):
        return lightness, False
    soft_mask = cv2.GaussianBlur(ink_mask, (3, 3), 0).astype(np.float32) / 255.0
    strength = float(np.clip(0.18 + (100.0 - clarity_score) * 0.0022, 0.18, 0.40))
    if noise_score > NOISE_THRESHOLD * 1.5:
        # Denoising ran first; use a lower cap on noisy pages to avoid bringing
        # any remaining grain forward.
        strength = min(strength, 0.32)
    desired_deepening = np.clip(78.0 - local_darkness, 0.0, 46.0)
    adjustment = np.minimum(desired_deepening * strength * soft_mask, 18.0)
    adjustment[~eligible] = 0.0
    if not np.any(adjustment > 0.25):
        return lightness, False
    enhanced = np.clip(source - adjustment, 0, 255).astype(np.uint8)
    return enhanced, not np.array_equal(enhanced, lightness)


def _apply_text_strength(image, noise_score, clarity_score):
    changed = False

    def operation(lightness):
        nonlocal changed
        enhanced, changed = _strengthen_faint_text(lightness, noise_score, clarity_score)
        return enhanced

    return _map_lightness(image, operation), changed


def restore_image(image, quality=None):
    """Denoise first, then adapt contrast, sharpening and faint-text strength."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        raise ValueError("A valid image array is required.")
    quality = quality or {}
    result = image.copy()
    applied = []
    skipped = []

    noise = float(quality.get("noise_score", 0) or 0)
    contrast = float(quality.get("contrast", 255) or 0)
    blur = float(quality.get("blur_score", 999) or 0)

    if noise > NOISE_THRESHOLD:
        # Denoise chroma as well as luminance: leaving chroma noise untouched
        # makes colored speckle more visible after contrast enhancement.
        luminance_strength = float(np.clip(noise * 0.65, 5.0, 14.0))
        if result.ndim == 3:
            chroma_strength = float(np.clip(noise * 0.9, 6.0, 18.0))
            result = cv2.fastNlMeansDenoisingColored(
                result, None, luminance_strength, chroma_strength, 7, 21
            )
        else:
            result = cv2.fastNlMeansDenoising(
                result, None, luminance_strength, 7, 21
            )
        applied.append({"name": "adaptive color-aware denoising", "reason": "Possible scan noise detected"})
    else:
        skipped.append({"name": "denoising", "reason": "Noise level did not exceed the rule threshold"})

    if contrast < 35:
        # Blend CLAHE with the denoised luminance. This raises faint ink while
        # limiting background grain and large brightness shifts.
        contrast_weight = 0.65 if noise > NOISE_THRESHOLD else 0.55
        clip_limit = 2.0 if noise > NOISE_THRESHOLD else 1.6

        def enhance_contrast(lightness):
            equalized = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8)).apply(lightness)
            return cv2.addWeighted(lightness, 1.0 - contrast_weight, equalized, contrast_weight, 0)

        result = _map_lightness(result, enhance_contrast)
        applied.append({"name": "noise-aware CLAHE contrast enhancement", "reason": "Low contrast detected"})
    else:
        skipped.append({"name": "CLAHE contrast enhancement", "reason": "Contrast is acceptable by heuristic"})

    if blur < BLUR_THRESHOLD:
        # Keep unsharp masking moderate: stronger values amplify scan grain and
        # can create halos around small characters.
        amount = 1.45 if blur < 20 else 1.15
        blur_radius = 1.0 if blur < 20 else 0.8
        threshold = float(np.clip(noise * 0.25, 1.8, 4.5)) if noise > NOISE_THRESHOLD else 2.2

        def sharpen_edges(lightness):
            base = lightness.astype(np.float32)
            low_frequency = cv2.GaussianBlur(lightness, (0, 0), blur_radius).astype(np.float32)
            high_frequency = base - low_frequency
            edge_mask = np.abs(high_frequency) > threshold
            sharpened = base + amount * high_frequency * edge_mask
            return np.clip(sharpened, 0, 255).astype(np.uint8)

        result = _map_lightness(result, sharpen_edges)
        applied.append({"name": "controlled edge sharpening", "reason": "Weak edge strength detected"})
    else:
        skipped.append({"name": "controlled edge sharpening", "reason": "Edge strength is acceptable by heuristic"})

    clarity = quality.get("text_clarity")
    ink_ratio = quality.get("text_ink_ratio")
    has_text_signal = (
        clarity is not None
        and ink_ratio is not None
        and 0.0001 <= float(ink_ratio) <= 0.30
    )
    high_noise = noise > NOISE_THRESHOLD * 1.5
    weak_text = has_text_signal and float(clarity) < TEXT_CLARITY_THRESHOLD
    if has_text_signal and (weak_text or high_noise):
        result, changed = _apply_text_strength(result, noise, float(clarity))
        reason = (
            f"High scan-noise estimate ({noise:.1f}); weak strokes were reinforced after denoising"
            if high_noise else f"Weak text-clarity estimate ({float(clarity):.1f}/100)"
        )
        if changed:
            applied.append({"name": "automatic text-clarity enhancement", "reason": reason})
        else:
            skipped.append({"name": "automatic text-clarity enhancement", "reason": "No faint ink pixels needed reinforcement"})
    else:
        reason = "No plausible text strokes were detected" if not has_text_signal else "Text clarity is acceptable by heuristic"
        skipped.append({"name": "automatic text-clarity enhancement", "reason": reason})

    return result, {"applied": applied, "skipped": skipped}


def bold_text_image(image):
    """Make document strokes visibly stronger without darkening the whole page."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        raise ValueError("A valid image array is required.")
    if image.dtype != np.uint8 or image.ndim not in (2, 3):
        raise ValueError("Image data must be an 8-bit grayscale or BGR array.")

    changed = False

    def strengthen(lightness):
        nonlocal changed
        height, width = lightness.shape[:2]
        smallest_side = min(height, width)
        if smallest_side < 3:
            return lightness

        block_size = min(35, smallest_side if smallest_side % 2 else smallest_side - 1)
        if block_size < 3:
            return lightness
        ink = cv2.adaptiveThreshold(
            lightness, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV, block_size, 4,
        )

        # Keep long document rules out of the text mask so the bold action
        # does not thicken table separators and create page-wide outlines.
        line_length = max(24, int(width * 0.08))
        line_candidates = cv2.morphologyEx(
            ink,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_RECT, (line_length, 1)),
        )
        component_count, labels, stats, _ = cv2.connectedComponentsWithStats(
            line_candidates, connectivity=8
        )
        line_mask = np.zeros_like(ink)
        max_line_thickness = max(4, int(height * 0.01))
        for component in range(1, component_count):
            _, _, component_width, component_height, _ = stats[component]
            if component_width >= line_length and component_height <= max_line_thickness:
                line_mask[labels == component] = 255
        protected_lines = cv2.dilate(
            line_mask,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
            iterations=1,
        )
        ink[protected_lines > 0] = 0

        ink_ratio = float(np.count_nonzero(ink)) / float(ink.size)
        if ink_ratio < 0.0001 or ink_ratio > 0.30:
            return lightness

        # Use an odd centered kernel to expand selected strokes symmetrically.
        # Only the selection mask is dilated; pixels change in luminance only.
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        expanded = cv2.dilate(ink, kernel, iterations=1)
        expanded[protected_lines > 0] = 0

        sigma = float(np.clip(smallest_side / 45.0, 3.0, 9.0))
        local_background = cv2.GaussianBlur(
            lightness, (0, 0), sigmaX=sigma
        ).astype(np.float32)
        source = lightness.astype(np.float32)
        darkness = local_background - source
        # The blurred local background can be darker than adjacent paper near
        # a stroke, so negative local contrast is expected on the expansion.
        selected = (expanded > 0) & (darkness < 100.0)
        if not np.any(selected):
            return lightness

        desired_deepening = np.clip(64.0 - darkness, 0.0, 42.0) * 0.72
        adjustment = np.minimum(desired_deepening, 30.0)
        adjustment[~selected] = 0.0
        if not np.any(adjustment > 0.5):
            return lightness
        changed = True
        return np.clip(source - adjustment, 0, 255).astype(np.uint8)

    bolded = _map_lightness(image, strengthen)
    if not changed:
        return image.copy(), {
            "applied": [],
            "skipped": [{"name": "image-based text boldening", "reason": "No plausible text strokes were found"}],
        }
    return bolded, {
        "applied": [{
            "name": "image-based text boldening",
            "reason": "Adaptive-threshold strokes expanded symmetrically by one pixel with capped luminance deepening; long rules were excluded",
        }],
        "skipped": [],
    }
