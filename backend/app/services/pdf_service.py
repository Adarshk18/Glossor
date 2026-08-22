from pypdf import PdfReader


class PDFExtractionError(Exception):
    pass


def extract_text_from_pdf(file_path: str) -> str:
    try:
        reader = PdfReader(file_path)
    except Exception as e:
        raise PDFExtractionError(f"Failed to read PDF file: {e}") from e

    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as e:
            raise PDFExtractionError(
                "This PDF is password-protected and cannot be processed."
            ) from e

    page_texts = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""

        if text.strip():
            page_texts.append(f"[Page {page_number}]\n{text.strip()}")

    full_text = "\n\n".join(page_texts)

    if not full_text.strip():
        raise PDFExtractionError("No extractable text found in the PDF.")

    return full_text
