"""OCR preprocessing (OpenCV + Pillow) and Tesseract OCR service with confidence tracking."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pytesseract
from PIL import Image, ImageFilter, ImageOps

from app.config import get_settings

try:
    import cv2  # type: ignore
except Exception:
    cv2 = None


@dataclass
class OcrResult:
    success: bool
    text: str
    confidence: Optional[float] = None
    error: Optional[str] = None


def resolve_tesseract_executable(configured_cmd: Optional[str] = None) -> Optional[str]:
    """Locate the Tesseract executable from config, PATH, or common install locations."""
    candidates = []
    if configured_cmd:
        candidates.append(configured_cmd)
    env_cmd = os.environ.get("TESSERACT_CMD")
    if env_cmd:
        candidates.append(env_cmd)
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        candidates.append(which_cmd)
    local_programs_tess = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe"
    candidates.extend(
        [
            str(local_programs_tess),
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            "/usr/bin/tesseract",
            "/usr/local/bin/tesseract",
        ]
    )
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


def _deskew_with_opencv(gray_arr: np.ndarray) -> np.ndarray:
    if cv2 is None:
        return gray_arr
    try:
        inverted = cv2.bitwise_not(gray_arr)
        _, thresh = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 25:
            return gray_arr
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) < 0.5 or abs(angle) > 20:
            return gray_arr
        h, w = gray_arr.shape[:2]
        center = (w // 2, h // 2)
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(gray_arr, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    except Exception:
        return gray_arr


def preprocess_image_for_ocr(image: Image.Image) -> Image.Image:
    """Correct rotation/skew, reduce noise, and enhance contrast without altering meaning."""
    gray = ImageOps.grayscale(image)
    if cv2 is not None:
        try:
            arr = np.array(gray)
            denoised = cv2.medianBlur(arr, 3)
            deskewed = _deskew_with_opencv(denoised)
            gray = Image.fromarray(deskewed)
        except Exception:
            pass
    contrasted = ImageOps.autocontrast(gray, cutoff=1)
    sharpened = contrasted.filter(ImageFilter.SHARPEN)
    return sharpened


def run_ocr_on_image(image: Image.Image, lang: Optional[str] = None) -> OcrResult:
    """Run Tesseract OCR on a Pillow image and capture word-level mean confidence."""
    settings = get_settings()
    ocr_lang = lang or settings.ocr_languages or "eng"
    tesseract_exe = resolve_tesseract_executable(settings.tesseract_cmd)
    if tesseract_exe:
        pytesseract.pytesseract.tesseract_cmd = tesseract_exe

    try:
        processed = preprocess_image_for_ocr(image)
        text = pytesseract.image_to_string(processed, lang=ocr_lang)
        confidence: Optional[float] = None
        try:
            data = pytesseract.image_to_data(processed, lang=ocr_lang, output_type=pytesseract.Output.DICT)
            confs = [float(c) for c in data.get("conf", []) if str(c).lstrip("-").isdigit() and float(c) >= 0]
            if confs:
                confidence = round(sum(confs) / len(confs), 2)
        except Exception:
            # Mocked image_to_string in tests or minimal Tesseract installs may not support image_to_data
            confidence = None
        return OcrResult(success=True, text=(text or "").strip(), confidence=confidence)
    except pytesseract.TesseractNotFoundError:
        return OcrResult(
            success=False,
            text="",
            error=(
                "Tesseract OCR executable not found. Install Tesseract OCR and set "
                "TESSERACT_CMD or add it to PATH to process scanned pages."
            ),
        )
    except Exception as exc:  # pragma: no cover
        return OcrResult(
            success=False,
            text="",
            error=f"OCR processing failed: {exc}",
        )
