from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.errors import install_error_handlers
from app.routers import auth, documents, chat


app = FastAPI(
    title="Glossor",
    description="Upload documents and chat with them",
    version="0.1.0",
)

# Plain-language error messages. Installed before CORSMiddleware so the
# catch-all for unexpected errors runs inside CORS.
install_error_handlers(app)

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
        "model": settings.ANTHROPIC_CHAT_MODEL,
    }


@app.get("/", tags=["health"])
def root():
    return {
        "message": "Glossor API is running. See /docs for interactive API documentation."
    }
