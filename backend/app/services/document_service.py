import logging
import os
import uuid
from pathlib import Path

import anthropic
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Document
from app.services import llm_service
from app.services.pdf_service import PDFExtractionError, count_pdf_pages

logger = logging.getLogger(__name__)

UPLOAD_FAILED_MESSAGE = (
    "We couldn't get this PDF ready for Claude. Please delete it and upload it again."
)
PROCESSING_FAILED_MESSAGE = (
    "Something went wrong while reading this PDF. Please delete it and upload it again."
)


def process_document(document_id: uuid.UUID) -> None:
    """Send an uploaded PDF to Anthropic's Files API (background task).

    Runs with its own database session: the request's session is closed once
    the upload response has been sent.
    """
    db = SessionLocal()
    file_id: str | None = None
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if document is None:
            return

        document.status = "processing"
        db.commit()

        try:
            page_count = count_pdf_pages(document.file_path)
            data = Path(document.file_path).read_bytes()
            # Named by the document id: user file names can hold characters
            # the Files API rejects, and the title Claude sees is set per
            # request anyway.
            file_id = llm_service.upload_pdf(f"{document.id}.pdf", data)

            document.anthropic_file_id = file_id
            document.page_count = page_count
            document.status = "completed"
            document.error_message = None
            db.commit()
        except PDFExtractionError as e:
            db.rollback()
            _mark_failed(db, document_id, str(e))
        except anthropic.APIError:
            db.rollback()
            logger.exception("Uploading document %s to Anthropic failed", document_id)
            _mark_failed(db, document_id, UPLOAD_FAILED_MESSAGE)
        except Exception:
            db.rollback()
            logger.exception("Document %s failed during processing", document_id)
            # The PDF may have reached Anthropic before saving the result
            # failed (for example, the document was deleted meanwhile).
            if file_id is not None:
                _delete_quietly(file_id)
            _mark_failed(db, document_id, PROCESSING_FAILED_MESSAGE)
    finally:
        db.close()


def _delete_quietly(file_id: str) -> None:
    try:
        llm_service.delete_file(file_id)
    except Exception:
        logger.exception("Could not delete Anthropic file %s", file_id)


def _mark_failed(db: Session, document_id: uuid.UUID, error_message: str) -> None:
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        return
    document.status = "failed"
    document.error_message = error_message
    db.commit()


def delete_document(document: Document, db: Session) -> None:
    """Delete the PDF at Anthropic, the local copy, then the database row.

    Raises anthropic.APIError if Anthropic's copy could not be deleted, so
    the document stays listed and the user can try again.
    """
    if document.anthropic_file_id:
        llm_service.delete_file(document.anthropic_file_id)

    if os.path.exists(document.file_path):
        os.remove(document.file_path)

    db.delete(document)
    db.commit()
