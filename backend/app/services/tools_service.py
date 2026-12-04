from sqlalchemy.orm import Session
from app.models import Document
from app.services.embedding_service import embed_query
from app.services.qdrant_service import search_similar_chunks


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_document",
            "description": (
                "Search the user's uploaded document for passages "
                "relevant to a specific query. Use this whenever the "
                "user asks a question about the CONTENT of the "
                "document — facts, figures, explanations, or anything "
                "that would require reading the document to answer "
                "accurately. Returns the most relevant text passages."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "A focused search query capturing what "
                            "information is needed — not necessarily "
                            "the user's exact wording. E.g. if the user "
                            "asks 'how much did I get charged and "
                            "when', a good query is 'invoice amount "
                            "and date'."
                        ),
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_document_info",
            "description": (
                "Returns basic metadata about the current document: "
                "its filename and when it was uploaded. Use this for "
                "questions ABOUT the document itself (e.g. 'what file "
                "is this?', 'when did I upload this?'), not questions "
                "about its content."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]


def execute_search_document(query: str, document_id: str, owner_id: str) -> str:
    query_embedding = embed_query(query)
    results = search_similar_chunks(
        query_embedding=query_embedding,
        document_id=document_id,
        owner_id=owner_id,
        top_k=5,
    )

    if not results:
        return "No relevant passages were found in the document for this query. "

    formatted = "\n\n---\n\n".join(
        f"[Relevance score: {r['score']:.2f}]\n{r['content']}" for r in results
    )

    return formatted


def execute_get_document_info(document_id: str, db: Session) -> str:
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        return "Document not found."

    return (
        f"Filename: {document.filename}\n"
        f"Uploaded: {document.created_at.isoformat()}\n"
        f"Status: {document.status}"
    )


def execute_tool_call(
        tool_name: str,
        tool_arguments: dict,
        document_id: str,
        owner_id: str,
        db: Session,
) -> str:
    if tool_name == "search_document":
        return execute_search_document(
            query=tool_arguments.get("query", ""),
            document_id=document_id,
            owner_id=owner_id,
        )

    elif tool_name == "get_document_info":
        return execute_get_document_info(document_id=document_id, db=db)
    else:
        return f"Unknown tool: {tool_name}"
