from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import auth, documents, chat
from app.services.qdrant_service import ensure_collection_exists


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        ensure_collection_exists()
    except Exception as exc:
        raise RuntimeError(
            f"Could not connect to Qdrant at {settings.QDRANT_URL}: {exc}"
        ) from exc
    yield


app = FastAPI(
    title="Glossor",
    description="Upload documents and chat with them",
    version="0.1.0",
    lifespan=lifespan,
)

origins = [
    origin.strip()
    for origin in settings.FRONTEND_ORIGINS.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/health", tags=["health"])
def healthcheck():
    return {
        "status": "ok",
        "environment": settings.ENVIRONMENT,
        "chat_providers": settings.chat_provider_order,
        "embedding_provider": settings.EMBEDDING_PROVIDER,
    }


@app.get("/", tags=["health"])
def root():
    return {
        "message": "Glossor API is running. See /docs for interactive API documentation."
    }
