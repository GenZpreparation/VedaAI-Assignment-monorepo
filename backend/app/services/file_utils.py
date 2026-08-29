"""
Turns an uploaded file (PDF or image) into a list of page PNG images on disk.
Everything downstream (extraction, highlighting) works purely in terms of
"pages" so the rest of the app doesn't care whether the teacher uploaded a
5-page PDF or a single JPEG photo of a page.
"""
import os
from dataclasses import dataclass

import fitz  # PyMuPDF
from PIL import Image

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
PDF_EXTENSIONS = {".pdf"}


@dataclass
class RenderedPage:
    page_number: int  # 1-indexed
    path: str
    width: int
    height: int


def is_supported_file(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in IMAGE_EXTENSIONS or ext in PDF_EXTENSIONS


def render_upload_to_pages(
    source_path: str, out_dir: str, dpi: int = 200
) -> list[RenderedPage]:
    """
    Converts the uploaded file at `source_path` into one PNG per page inside
    `out_dir`, named page_1.png, page_2.png, ...
    """
    os.makedirs(out_dir, exist_ok=True)
    ext = os.path.splitext(source_path)[1].lower()
    pages: list[RenderedPage] = []

    if ext in PDF_EXTENSIONS:
        doc = fitz.open(source_path)
        zoom = dpi / 72  # PDF points are 72 per inch
        matrix = fitz.Matrix(zoom, zoom)
        try:
            for i, page in enumerate(doc, start=1):
                pix = page.get_pixmap(matrix=matrix)
                out_path = os.path.join(out_dir, f"page_{i}.png")
                pix.save(out_path)
                pages.append(RenderedPage(i, out_path, pix.width, pix.height))
        finally:
            doc.close()
    elif ext in IMAGE_EXTENSIONS:
        with Image.open(source_path) as img:
            img = img.convert("RGB")
            out_path = os.path.join(out_dir, "page_1.png")
            img.save(out_path, format="PNG")
            pages.append(RenderedPage(1, out_path, img.width, img.height))
    else:
        raise ValueError(f"Unsupported file type: {ext}")

    if not pages:
        raise ValueError("No pages could be extracted from the uploaded file.")

    return pages
