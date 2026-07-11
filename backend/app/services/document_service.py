import uuid

from sqlalchemy.orm import Session
from app.models import Document, Chunk
from app.services.pdf_service import extract_text_from_pdf, PDFExtractionError
from app.services.chunking_service import chunk_text, count_tokens
from app.services.embedding_service import embed_texts_batch
from app.services.qdrant_service import (
    upsert_chunk_vector, delete_document_vectors)


def process_document(document_id: uuid.UUID, db: Session) -> None:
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
                "Document produced no usable chunks after processing.")

        embeddings = embed_texts_batch(text_chunks)

        for index, (chunk_content, embedding) in enumerate(zip(text_chunks, embeddings)):
            vector_id = str(uuid.uuid4())

            chunk_row = Chunk(
                document_id=document.id,
                chunk_index=index,
                content=chunk_content,
                vector_id=vector_id,
                token_count=count_tokens(chunk_content),
            )
            db.add(chunk_row)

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
        _mark_failed(document, db, str(e))

    except Exception as e:
        _mark_failed(
            document, db, f"An Unexpected error occurrred dutring processing: {e}")


def _mark_failed(document: Document, db: Session, error_message: str) -> None:
    document.status = "failed"
    document.error_message = error_message
    db.commit()


def delete_document(document: Document, db: Session) -> None:
    delete_document_vectors(document_id=str(
        document.id), owner_id=str(document.owner_id))
    db.delete(document)
    db.commit()
