
import re
from tools.pdf_tools import read_document


def normalize_heading(text: str) -> str:
    """Remove common heading markers before comparing text."""
    text = text.strip()

    # Remove Markdown heading markers.
    text = re.sub(r"^#{1,6}\s*", "", text)

    # Remove numbering such as 1. or 2).
    text = re.sub(r"^\d+[.)]\s*", "", text)

    # Remove trailing punctuation.
    text = text.strip(" :.-")

    return text.casefold()


def search_evidence(path: str, query: str) -> dict:
    """Search PDF text and distinguish headings from ordinary mentions."""

    if not query or not query.strip():
        return {"error": "Search query cannot be empty."}

    result = read_document(path)

    if "error" in result:
        return result

    matches = []
    heading_matches = []
    mentions = []

    for page in result["pages"]:
        for line in page["text"].splitlines():
            line = line.strip()

            if not line:
                continue

            if re.search(re.escape(query), line, re.IGNORECASE):
                item = {
                    "page": page["page"],
                    "passage": line
                }

                matches.append(item)

                if normalize_heading(line) == normalize_heading(query):
                    heading_matches.append(item)
                else:
                    mentions.append(item)

    return {
        "file": result["file"],
        "query": query,
        "heading_matches": heading_matches[:20],
        "mentions": mentions[:20],
        "matches": matches[:20],
        "count": len(matches),
        "heading_count": len(heading_matches),
        "mention_count": len(mentions)
    }
