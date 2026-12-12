"""Page-by-page document processor for PDFs (text, scanned, mixed), TXT, and JPG/PNG images."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image
from pypdf import PdfReader

from app.config import get_settings
from app.services.ocr_service import run_ocr_on_image

try:
    import fitz as _fitz  # PyMuPDF
except Exception:
    _fitz = None


class CorruptedOrEncryptedDocumentError(RuntimeError):
    """Raised explicitly when a PDF is corrupted or password-protected."""


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    extraction_method: str  # pymupdf_text | pypdf_text | tesseract_ocr | plain_text | failed
    ocr_applied: bool
    extraction_status: str  # success | empty | failed
    printed_page_label: Optional[str] = None
    ocr_confidence: Optional[float] = None
    error_message: Optional[str] = None


@dataclass
class ExtractedDocumentResult:
    page_count: int
    metadata: Dict[str, Any]
    pages: List[ExtractedPage] = field(default_factory=list)
    ocr_pages: List[int] = field(default_factory=list)
    failed_pages: List[Dict[str, Any]] = field(default_factory=list)


def _extract_plain_text_document(file_path: Path) -> ExtractedDocumentResult:
    try:
        raw = file_path.read_text(encoding="utf-8", errors="replace").strip()
        status = "success" if raw else "empty"
        page = ExtractedPage(
            page_number=1,
            printed_page_label="1",
            text=raw,
            extraction_method="plain_text",
            ocr_applied=False,
            extraction_status=status,
            error_message=None if raw else "Supporting text file contains no text.",
        )
        failed = [] if raw else [{"page_number": 1, "reason": "Empty text document"}]
        return ExtractedDocumentResult(
            page_count=1,
            metadata={"format": "text/plain", "filename": file_path.name},
            pages=[page],
            ocr_pages=[],
            failed_pages=failed,
        )
    except Exception as exc:
        return ExtractedDocumentResult(
            page_count=1,
            metadata={"format": "text/plain", "filename": file_path.name},
            pages=[
                ExtractedPage(
                    page_number=1,
                    printed_page_label="1",
                    text="",
                    extraction_method="failed",
                    ocr_applied=False,
                    extraction_status="failed",
                    error_message=str(exc),
                )
            ],
            ocr_pages=[],
            failed_pages=[{"page_number": 1, "reason": str(exc)}],
        )


def _extract_image_document(file_path: Path) -> ExtractedDocumentResult:
    ocr_pages: List[int] = []
    failed_pages: List[Dict[str, Any]] = []
    try:
        with Image.open(file_path) as img:
            ocr_res = run_ocr_on_image(img.convert("RGB"))
        if ocr_res.success and ocr_res.text:
            ocr_pages.append(1)
            page = ExtractedPage(
                page_number=1,
                printed_page_label="1",
                text=ocr_res.text,
                extraction_method="tesseract_ocr",
                ocr_applied=True,
                ocr_confidence=ocr_res.confidence,
                extraction_status="success",
            )
        elif ocr_res.success:
            reason = "Image contains no machine-readable text after OCR."
            failed_pages.append({"page_number": 1, "reason": reason})
            page = ExtractedPage(
                page_number=1,
                printed_page_label="1",
                text="",
                extraction_method="tesseract_ocr",
                ocr_applied=True,
                ocr_confidence=ocr_res.confidence,
                extraction_status="empty",
                error_message=reason,
            )
        else:
            reason = ocr_res.error or "OCR failed on image."
            failed_pages.append({"page_number": 1, "reason": reason})
            page = ExtractedPage(
                page_number=1,
                printed_page_label="1",
                text="",
                extraction_method="failed",
                ocr_applied=True,
                extraction_status="failed",
                error_message=reason,
            )
        return ExtractedDocumentResult(
            page_count=1,
            metadata={"format": file_path.suffix.lower().lstrip("."), "filename": file_path.name},
            pages=[page],
            ocr_pages=ocr_pages,
            failed_pages=failed_pages,
        )
    except Exception as exc:
        raise CorruptedOrEncryptedDocumentError(f"Corrupted or unreadable image file: {exc}") from exc


def _apply_ocr_to_page_images(
    images: List[Image.Image],
    page_number: int,
    printed_label: Optional[str],
    sparse_text: str,
    native_method: str,
    ocr_pages: List[int],
    failed_pages: List[Dict[str, Any]],
) -> ExtractedPage:
    if not images:
        reason = "Low/no extractable text and no embedded page images rendered for OCR."
        failed_pages.append({"page_number": page_number, "reason": reason})
        return ExtractedPage(
            page_number=page_number,
            printed_page_label=printed_label,
            text=sparse_text,
            extraction_method=native_method if sparse_text else "failed",
            ocr_applied=False,
            extraction_status="empty" if not sparse_text else "success",
            error_message=reason if not sparse_text else None,
        )

    ocr_chunks: List[str] = []
    ocr_confs: List[float] = []
    ocr_errors: List[str] = []
    for img in images:
        ocr_res = run_ocr_on_image(img)
        if ocr_res.success and ocr_res.text:
            ocr_chunks.append(ocr_res.text)
            if ocr_res.confidence is not None:
                ocr_confs.append(ocr_res.confidence)
        elif not ocr_res.success and ocr_res.error:
            ocr_errors.append(ocr_res.error)

    combined_ocr = "\n".join(ocr_chunks).strip()
    mean_conf = round(sum(ocr_confs) / len(ocr_confs), 2) if ocr_confs else None
    if combined_ocr:
        merged_text = combined_ocr
        if sparse_text and sparse_text not in combined_ocr:
            merged_text = f"{sparse_text}\n{combined_ocr}".strip()
        ocr_pages.append(page_number)
        return ExtractedPage(
            page_number=page_number,
            printed_page_label=printed_label,
            text=merged_text,
            extraction_method="tesseract_ocr",
            ocr_applied=True,
            ocr_confidence=mean_conf,
            extraction_status="success",
        )

    if ocr_errors:
        reason = ocr_errors[0]
        failed_pages.append({"page_number": page_number, "reason": reason})
        return ExtractedPage(
            page_number=page_number,
            printed_page_label=printed_label,
            text=sparse_text,
            extraction_method=native_method if sparse_text else "failed",
            ocr_applied=True,
            extraction_status="failed",
            error_message=reason,
        )

    if sparse_text:
        return ExtractedPage(
            page_number=page_number,
            printed_page_label=printed_label,
            text=sparse_text,
            extraction_method=native_method,
            ocr_applied=True,
            extraction_status="success",
        )

    reason = "Page appears blank or contains no machine-readable text after OCR."
    failed_pages.append({"page_number": page_number, "reason": reason})
    return ExtractedPage(
        page_number=page_number,
        printed_page_label=printed_label,
        text="",
        extraction_method="tesseract_ocr",
        ocr_applied=True,
        extraction_status="empty",
        error_message=reason,
    )


def _extract_with_pymupdf(file_path: Path) -> ExtractedDocumentResult:
    settings = get_settings()
    pages: List[ExtractedPage] = []
    ocr_pages: List[int] = []
    failed_pages: List[Dict[str, Any]] = []

    try:
        doc = _fitz.open(str(file_path))
    except Exception as exc:
        raise CorruptedOrEncryptedDocumentError(f"Corrupted or unreadable PDF: {exc}") from exc

    with doc:
        if getattr(doc, "needs_pass", False):
            raise CorruptedOrEncryptedDocumentError("PDF is password-protected and cannot be extracted without decryption.")
        raw_meta = doc.metadata or {}
        metadata = {k: str(v) for k, v in raw_meta.items() if v}
        metadata["page_count"] = doc.page_count
        metadata["extractor"] = "pymupdf"

        for idx in range(doc.page_count):
            page_number = idx + 1
            try:
                page = doc.load_page(idx)
                printed_label = page.get_label() or str(page_number)
                extracted_text = (page.get_text("text") or "").strip()
                if len(extracted_text) >= settings.ocr_min_text_chars:
                    pages.append(
                        ExtractedPage(
                            page_number=page_number,
                            printed_page_label=printed_label,
                            text=extracted_text,
                            extraction_method="pymupdf_text",
                            ocr_applied=False,
                            extraction_status="success",
                        )
                    )
                    continue

                pix = page.get_pixmap(dpi=settings.ocr_dpi, alpha=False)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                pages.append(
                    _apply_ocr_to_page_images(
                        [img], page_number, printed_label, extracted_text, "pymupdf_text", ocr_pages, failed_pages
                    )
                )
            except Exception as exc:
                reason = f"Page extraction error: {exc}"
                failed_pages.append({"page_number": page_number, "reason": reason})
                pages.append(
                    ExtractedPage(
                        page_number=page_number,
                        printed_page_label=str(page_number),
                        text="",
                        extraction_method="failed",
                        ocr_applied=False,
                        extraction_status="failed",
                        error_message=reason,
                    )
                )

        return ExtractedDocumentResult(
            page_count=doc.page_count,
            metadata=metadata,
            pages=pages,
            ocr_pages=ocr_pages,
            failed_pages=failed_pages,
        )


def _extract_with_pypdf(file_path: Path) -> ExtractedDocumentResult:
    settings = get_settings()
    pages: List[ExtractedPage] = []
    ocr_pages: List[int] = []
    failed_pages: List[Dict[str, Any]] = []

    try:
        reader = PdfReader(str(file_path))
    except Exception as exc:
        raise CorruptedOrEncryptedDocumentError(f"Corrupted or unreadable PDF: {exc}") from exc

    if reader.is_encrypted:
        raise CorruptedOrEncryptedDocumentError("PDF is password-protected and cannot be extracted without decryption.")

    raw_meta = reader.metadata or {}
    metadata = {str(k).lstrip("/"): str(v) for k, v in raw_meta.items() if v}
    metadata["page_count"] = len(reader.pages)
    metadata["extractor"] = "pypdf_fallback"

    try:
        labels = list(reader.page_labels)
    except Exception:
        labels = []

    for idx, page in enumerate(reader.pages):
        page_number = idx + 1
        printed_label = str(labels[idx]) if idx < len(labels) and labels[idx] else str(page_number)
        try:
            extracted_text = (page.extract_text() or "").strip()
            if len(extracted_text) >= settings.ocr_min_text_chars:
                pages.append(
                    ExtractedPage(
                        page_number=page_number,
                        printed_page_label=printed_label,
                        text=extracted_text,
                        extraction_method="pypdf_text",
                        ocr_applied=False,
                        extraction_status="success",
                    )
                )
                continue

            page_images: List[Image.Image] = []
            try:
                for img_file in getattr(page, "images", []):
                    page_images.append(Image.open(io.BytesIO(img_file.data)))
            except Exception:
                pass

            pages.append(
                _apply_ocr_to_page_images(
                    page_images, page_number, printed_label, extracted_text, "pypdf_text", ocr_pages, failed_pages
                )
            )
        except Exception as exc:
            reason = f"Page extraction error: {exc}"
            failed_pages.append({"page_number": page_number, "reason": reason})
            pages.append(
                ExtractedPage(
                    page_number=page_number,
                    printed_page_label=printed_label,
                    text="",
                    extraction_method="failed",
                    ocr_applied=False,
                    extraction_status="failed",
                    error_message=reason,
                )
            )

    return ExtractedDocumentResult(
        page_count=len(reader.pages),
        metadata=metadata,
        pages=pages,
        ocr_pages=ocr_pages,
        failed_pages=failed_pages,
    )


def extract_document_pages(file_path: Path) -> ExtractedDocumentResult:
    """Extract metadata and page-by-page text from PDF (text/scanned/mixed), TXT, or JPG/PNG."""
    ext = file_path.suffix.lower()
    if ext == ".txt":
        return _extract_plain_text_document(file_path)
    if ext in {".jpg", ".jpeg", ".png"}:
        return _extract_image_document(file_path)
    if _fitz is not None:
        return _extract_with_pymupdf(file_path)
    return _extract_with_pypdf(file_path)
