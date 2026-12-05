
from pathlib import Path
import pymupdf


def check_file_metadata(path: str) -> dict:
    """Check a PDF's file type and page count."""
    file = Path(path)

    if not file.is_file():
        return {"error": f"File not found: {path}"}

    if file.suffix.lower() != ".pdf":
        return {"error": "Unsupported file format. Only PDF files are accepted."}

    try:
        with pymupdf.open(file) as doc:
            return {
                "file": file.name,
                "file_type": "PDF",
                "page_count": len(doc)
            }
    except Exception as e:
        return {"error": f"Could not read PDF: {e}"}


def read_document(path: str) -> dict:
    """Extract text from a PDF, preserving page references."""
    file = Path(path)

    if not file.is_file():
        return {"error": f"File not found: {path}"}

    if file.suffix.lower() != ".pdf":
        return {"error": "Unsupported file format. Only PDF files are accepted."}

    try:
        with pymupdf.open(file) as doc:
            pages = []

            for number, page in enumerate(doc, start=1):
                pages.append({
                    "page": number,
                    "text": page.get_text("text")
                })

            return {
                "file": file.name,
                "page_count": len(doc),
                "pages": pages
            }

    except Exception as e:
        return {"error": f"Could not read PDF: {e}"}
