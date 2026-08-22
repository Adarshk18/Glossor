import logging
import uuid

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Chunk, Document
from app.services.chunking_service import chunk_text, count_tokens
from app.services.embedding_service import embed_texts_batch
from app.services.pdf_service import PDFExtractionError, extract_text_from_pdf
from app.services.qdrant_service import delete_document_vectors, upsert_chunk_vector

logger = logging.getLogger(__name__)


def process_document(document_id: uuid.UUID) -> None:
    """Ingest a PDF in a background task using a fresh database session."""
    db = SessionLocal()
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if document is None:
            return

        document.status = "processing"
        db.commit()

        try:
            raw_text = extract_text_from_pdf(document.file_path)
            text_chunks = chunk_text(raw_text)

            if not text_chunks:
                raise ValueError(
                    "Document produced no usable chunks after processing."
                )

            embeddings = embed_texts_batch(text_chunks)

            for index, (chunk_content, embedding) in enumerate(
                zip(text_chunks, embeddings)
            ):
                vector_id = str(uuid.uuid4())
                db.add(
                    Chunk(
                        document_id=document.id,
                        chunk_index=index,
                        content=chunk_content,
                        vector_id=vector_id,
                        token_count=count_tokens(chunk_content),
                    )
                )
                upsert_chunk_vector(
                    vector_id=vector_id,
                    embedding=embedding,
                    document_id=str(document_id),
                    owner_id=str(document.owner_id),
                    chunk_index=index,
                    content=chunk_content,
                )

            document.status = "completed"
            document.error_message = None
            db.commit()
        except PDFExtractionError as e:
            db.rollback()
            _mark_failed(db, document_id, str(e))
        except Exception as e:
            db.rollback()
            logger.exception("Document %s failed during processing", document_id)
            _mark_failed(
                db,
                document_id,
                f"An unexpected error occurred during processing: {e}",
            )
    finally:
        db.close()


def _mark_failed(db: Session, document_id: uuid.UUID, error_message: str) -> None:
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        return

    try:
        delete_document_vectors(
            document_id=str(document.id),
            owner_id=str(document.owner_id),
        )
    except Exception:
        logger.exception(
            "Failed to clean up Qdrant vectors after processing error for %s",
            document_id,
        )

    document.status = "failed"
    document.error_message = error_message
    db.commit()


def delete_document(document: Document, db: Session) -> None:
    delete_document_vectors(
        document_id=str(document.id),
        owner_id=str(document.owner_id),
    )
    db.delete(document)
    db.commit()
