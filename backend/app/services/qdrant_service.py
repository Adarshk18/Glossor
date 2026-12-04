
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue

from app.config import settings
from app.services.embedding_service import embedding_dimensions

client = QdrantClient(
    url=settings.QDRANT_URL,
    api_key=settings.QDRANT_API_KEY or None,
)


def collection_name() -> str:
    """One collection per embedding provider: their vectors are not comparable.

    OpenAI keeps the original name so existing deployments keep their data.
    """
    if settings.EMBEDDING_PROVIDER == "openai":
        return settings.QDRANT_COLLECTION_NAME
    return f"{settings.QDRANT_COLLECTION_NAME}_{settings.EMBEDDING_PROVIDER}"


def ensure_collection_exists() -> None:
    name = collection_name()
    size = embedding_dimensions()

    existing_names = [c.name for c in client.get_collections().collections]

    if name not in existing_names:
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=size, distance=Distance.COSINE),
        )
        return

    vectors = client.get_collection(name).config.params.vectors
    existing_size = getattr(vectors, "size", None)
    if existing_size is not None and existing_size != size:
        raise RuntimeError(
            f"Qdrant collection '{name}' stores {existing_size}-dimension vectors, "
            f"but the embedding model makes {size}-dimension ones. "
            "Set QDRANT_COLLECTION_NAME to a new name or delete the collection."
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
        collection_name=collection_name(),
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
        collection_name=collection_name(),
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
        collection_name=collection_name(),
        points_selector=Filter(
            must=[
                FieldCondition(key="document_id",
                               match=MatchValue(value=document_id)),
                FieldCondition(
                    key="owner_id", match=MatchValue(value=owner_id)),
            ]
        ),
    )
