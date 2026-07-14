"""
Quick diagnostic script - checks that chunks landed correctly in BOTH
Postgres and Qdrant after document ingestion. Safe to delete anytime.
Run with: python check_chunks.py
"""
from app.database import SessionLocal
from app.models import Chunk
from app.services.qdrant_service import client
from app.config import settings

db = SessionLocal()
chunks = db.query(Chunk).all()
print("Total chunks in Postgres:", len(chunks))
if chunks:
    print("Sample chunk content (first 150 chars):", chunks[0].content[:150])
db.close()

info = client.get_collection(settings.QDRANT_COLLECTION_NAME)
print("Vectors in Qdrant:", info.points_count)