from sqlalchemy.orm import Session
from app.models import Document
from app.services.embedding_service import embed_text
from app.services.qdrant_service import search_similar_chunks


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_document",
            "description": (
                "Search the user's uploaded document for passages"
                "relevant to a specific query. Use this whenever the"
                "user asks a question about the CONTENT or anything"
                "document - facts, figures, explanations, or anything"
                "that would require reading the document to answer"
                "accurately. Returns the most relevant text passeges."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            ""
                        )
                    }
                }
            }
        }
    }
]