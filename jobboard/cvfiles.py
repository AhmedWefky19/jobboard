"""Turn an uploaded CV file into plain text.

Only three formats are supported, each with the smallest library that does the
job: ``pypdf`` for PDF, ``python-docx`` for DOCX and a plain decode for TXT/MD.
A scanned PDF has no text layer, so it cannot be read here - the page says so
instead of pretending it worked.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from .matching import SUPPORTED_UPLOADS, CvError, MAX_UPLOAD_BYTES

_TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
_MAX_PAGES = 30


def _pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise CvError("Reading PDF files needs the 'pypdf' package (pip install pypdf).") from exc

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001 - any failure means "cannot open"
                raise CvError("This PDF is password protected. Save an unprotected copy.") from exc
        pages = [page.extract_text() or "" for page in reader.pages[:_MAX_PAGES]]
    except CvError:
        raise
    except Exception as exc:  # noqa: BLE001 - pypdf raises many different errors
        raise CvError("That PDF could not be opened. Try exporting it again, or paste the text.") from exc
    return "\n".join(pages)


def _docx_text(data: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise CvError(
            "Reading DOCX files needs the 'python-docx' package (pip install python-docx)."
        ) from exc

    try:
        document = Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise CvError("That DOCX file could not be opened. Save it again from Word or Google Docs.") from exc
    except Exception as exc:  # noqa: BLE001 - python-docx wraps several parsers
        raise CvError("That DOCX file could not be opened. Save it again from Word or Google Docs.") from exc

    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def _decode(data: bytes) -> str:
    for encoding in _TEXT_ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def extract_cv_text(filename: str, data: bytes) -> str:
    """Return the plain text of an uploaded CV, or raise ``CvError``."""
    name = (filename or "").strip()
    if not name:
        raise CvError("Choose a file first.")
    if not data:
        raise CvError("That file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise CvError(f"That file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_UPLOADS:
        raise CvError("Unsupported file type. Upload a PDF, DOCX, TXT or MD file, or paste the text.")

    if suffix == ".pdf":
        text = _pdf_text(data)
    elif suffix == ".docx":
        text = _docx_text(data)
    else:
        text = _decode(data)

    text = text.replace("\x00", " ").strip()
    if len(text) < 40:
        raise CvError(
            "No readable text was found in that file. A scanned PDF is just pictures - "
            "paste the text instead."
        )
    return text
