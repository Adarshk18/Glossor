
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue

from app.config import settings

client = QdrantClient(
    url=settings.QDRANT_URL,
    api_key=settings.QDRANT_API_KEY or None,
)

EMBEDDING_DIMENSIONS = 1536  # must match OPENAI_EMBEDDING_MODEL's output size


def ensure_collection_exists() -> None:

    collections = client.get_collections().collections
    existing_names = [c.name for c in collections]

    if settings.QDRANT_COLLECTION_NAME not in existing_names:
        client.create_collection(
            collection_name=settings.QDRANT_COLLECTION_NAME,
            vectors_config=VectorParams(
                size=EMBEDDING_DIMENSIONS,
                distance=Distance.COSINE,
            ),
        )


def upsert_chunk_vector(
    vector_id: str,
    embedding: list[float],
    document_id: str,
    owner_id: str,
    chunk_index: int,
    content: str,
) -> None:

    client.upsert(
        collection_name=settings.QDRANT_COLLECTION_NAME,
        points=[
            PointStruct(
                id=vector_id,
                vector=embedding,
                payload={
                    "document_id": document_id,
                    "owner_id": owner_id,
                    "chunk_index": chunk_index,
                    "content": content,
                },
            )
        ],
    )


def search_similar_chunks(
    query_embedding: list[float],
    document_id: str,
    owner_id: str,
    top_k: int = 5,
) -> list[dict]:

    results = client.search(
        collection_name=settings.QDRANT_COLLECTION_NAME,
        query_vector=query_embedding,
        query_filter=Filter(
            must=[
                FieldCondition(key="document_id",
                               match=MatchValue(value=document_id)),
                FieldCondition(
                    key="owner_id", match=MatchValue(value=owner_id)),
            ]
        ),
        limit=top_k,
    )

    return [
        {
            "content": point.payload["content"],
            "chunk_index": point.payload["chunk_index"],
            "score": point.score,
        }
        for point in results
    ]


def delete_document_vectors(document_id: str, owner_id: str) -> None:

    client.delete(
        collection_name=settings.QDRANT_COLLECTION_NAME,
        points_selector=Filter(
            must=[
                FieldCondition(key="document_id",
                               match=MatchValue(value=document_id)),
                FieldCondition(
                    key="owner_id", match=MatchValue(value=owner_id)),
            ]
        ),
    )
