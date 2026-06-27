import base64
import io
from typing import Union

import pypdf


def count_pdf_pages(content: bytes) -> int:
    reader = pypdf.PdfReader(io.BytesIO(content))
    return len(reader.pages)


def extract_pdf_text(content: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(content))
    parts = []
    for page in reader.pages:
        text = page.extract_text() or ""
        parts.append(text)
    return "\n".join(parts).strip()


def pdf_pages_as_base64_images(content: bytes, max_pages: int = 10) -> list[str]:
    """Render PDF pages as base64-encoded PNG images using pymupdf."""
    import fitz  # pymupdf

    doc = fitz.open(stream=content, filetype="pdf")
    images = []
    for i, page in enumerate(doc):
        if i >= max_pages:
            break
        mat = fitz.Matrix(2, 2)  # 2x zoom for readability
        pix = page.get_pixmap(matrix=mat)
        images.append(base64.standard_b64encode(pix.tobytes("png")).decode())
    doc.close()
    return images


def image_as_base64(content: bytes) -> str:
    return base64.standard_b64encode(content).decode()


def prepare_for_claude(
    content: bytes, mime_type: str
) -> Union[str, list[dict]]:
    """
    Returns either a plain text string (for text-extractable PDFs)
    or a list of Claude image content blocks (for images and scanned PDFs).
    """
    if mime_type == "application/pdf":
        text = extract_pdf_text(content)
        if len(text) > 100:
            return text
        # Scanned PDF — fall back to vision
        images = pdf_pages_as_base64_images(content)
        return [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}}
            for img in images
        ]

    if mime_type.startswith("image/"):
        b64 = image_as_base64(content)
        return [
            {"type": "image", "source": {"type": "base64", "media_type": mime_type, "data": b64}}
        ]

    raise ValueError(f"Unsupported MIME type: {mime_type}")
