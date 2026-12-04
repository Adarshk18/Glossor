from pypdf import PdfReader

# Claude reads PDFs of up to 600 pages (100 on models with less than a 1M
# token context window). Long PDFs can still exceed the context window,
# which shows up as an error when a question is asked.
MAX_PDF_PAGES = 600


class PDFExtractionError(Exception):
    pass


def count_pdf_pages(file_path: str) -> int:
    """Check that Claude can read the PDF, and return its page count."""
    try:
        reader = PdfReader(file_path)
    except Exception as e:
        raise PDFExtractionError(f"Failed to read PDF file: {e}") from e

    # Claude can't read password-protected or encrypted PDFs.
    if reader.is_encrypted:
        raise PDFExtractionError(
            "This PDF is password-protected or encrypted, so Claude can't read it. "
            "Remove the protection and upload it again."
        )

    try:
        page_count = len(reader.pages)
    except Exception as e:
        raise PDFExtractionError(f"Failed to read PDF file: {e}") from e

    if page_count == 0:
        raise PDFExtractionError("This PDF has no pages.")
    if page_count > MAX_PDF_PAGES:
        raise PDFExtractionError(
            f"This PDF has {page_count} pages; Claude reads at most "
            f"{MAX_PDF_PAGES} pages per PDF."
        )
    return page_count
