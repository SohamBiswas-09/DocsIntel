"""Configurable OpenCV image preprocessing pipeline for OCR."""

from collections.abc import Callable

import cv2
import numpy as np

from app.core.exceptions import BadRequestError


def resize_for_ocr(
    image: np.ndarray,
    *,
    min_dim: int = 800,
    max_dim: int = 2400,
) -> np.ndarray:
    """Scale small images up and overly large images down while preserving aspect ratio."""
    height, width = image.shape[:2]
    longest = max(height, width)

    if longest < min_dim:
        scale = min_dim / float(longest)
        interp = cv2.INTER_CUBIC
    elif longest > max_dim:
        scale = max_dim / float(longest)
        interp = cv2.INTER_AREA
    else:
        return image

    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    return cv2.resize(image, (new_w, new_h), interpolation=interp)


def to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convert an RGB image to single-channel grayscale."""
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)


def denoise_image(image: np.ndarray) -> np.ndarray:
    """Apply edge-preserving bilateral filtering to suppress scan speckle."""
    return cv2.bilateralFilter(image, d=5, sigmaColor=50, sigmaSpace=50)


def enhance_contrast(image: np.ndarray) -> np.ndarray:
    """Apply CLAHE local contrast enhancement."""
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    if image.ndim == 2:
        return clahe.apply(image)
    lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    enhanced_l = clahe.apply(l_channel)
    merged = cv2.merge((enhanced_l, a_channel, b_channel))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)


def adaptive_threshold(image: np.ndarray) -> np.ndarray:
    """Binarize a grayscale image using Gaussian adaptive thresholding."""
    gray = to_grayscale(image)
    return cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        15,
    )


def estimate_skew_angle(image: np.ndarray, *, max_angle: float = 15.0) -> float:
    """Estimate small document skew angle in degrees using foreground text contours."""
    gray = to_grayscale(image)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 50:
        return 0.0

    # minAreaRect expects (x, y) order
    points = coords[:, ::-1].astype(np.float32)
    rect = cv2.minAreaRect(points)
    angle = rect[-1]

    # Normalize OpenCV's [-90, 0) / [0, 90] angle conventions to [-45, 45]
    if angle < -45.0:
        angle = 90.0 + angle
    elif angle > 45.0:
        angle = angle - 90.0

    # Clamp to prevent accidental 90-degree rotation on sparse layouts
    if abs(angle) > max_angle or abs(angle) < 0.3:
        return 0.0
    return float(angle)


def deskew_image(image: np.ndarray, *, max_angle: float = 15.0) -> np.ndarray:
    """Rotate image to correct detected small skew angles."""
    angle = estimate_skew_angle(image, max_angle=max_angle)
    if angle == 0.0:
        return image

    height, width = image.shape[:2]
    center = (width / 2.0, height / 2.0)
    rot_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    border_val = (255, 255, 255) if image.ndim == 3 else 255
    return cv2.warpAffine(
        image,
        rot_matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_val,
    )


def _ensure_rgb(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
    return image


def _strategy_raw(image: np.ndarray) -> np.ndarray:
    return _ensure_rgb(image.copy())


def _strategy_light(image: np.ndarray) -> np.ndarray:
    resized = resize_for_ocr(image)
    return _ensure_rgb(enhance_contrast(resized))


def _strategy_deskew_denoise(image: np.ndarray) -> np.ndarray:
    resized = resize_for_ocr(image)
    deskewed = deskew_image(resized)
    denoised = denoise_image(deskewed)
    return _ensure_rgb(enhance_contrast(denoised))


def _strategy_binarized(image: np.ndarray) -> np.ndarray:
    resized = resize_for_ocr(image)
    deskewed = deskew_image(resized)
    denoised = denoise_image(to_grayscale(deskewed))
    binary = adaptive_threshold(denoised)
    return _ensure_rgb(binary)


PREPROCESSING_STRATEGIES: dict[str, Callable[[np.ndarray], np.ndarray]] = {
    "raw": _strategy_raw,
    "light": _strategy_light,
    "deskew_denoise": _strategy_deskew_denoise,
    "binarized": _strategy_binarized,
}


def preprocess_image(image: np.ndarray, strategy: str = "raw") -> np.ndarray:
    """Apply a named preprocessing strategy and return an RGB uint8 image."""
    func = PREPROCESSING_STRATEGIES.get(strategy)
    if func is None:
        allowed = ", ".join(sorted(PREPROCESSING_STRATEGIES))
        raise BadRequestError(f"Unknown preprocessing strategy '{strategy}'. Allowed: {allowed}")
    return func(image)
