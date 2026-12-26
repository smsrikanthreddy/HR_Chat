"""FastAPI application entrypoint for HR Chat."""

from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.agent import close_agent
from backend.chat_service import generate_reply
from backend.embeddings import get_embedding_model
from backend.schemas import ChatRequest, ChatResponse, HealthResponse
from backend.vector_store import close_pool, count_documents, get_database_url, get_pool

load_dotenv(override=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pre-warm embedding model and DB connection pool on startup."""
    get_embedding_model()
    if get_database_url():
        get_pool()
    try:
        yield
    finally:
        close_agent()
        close_pool()


app = FastAPI(
    title="HR Chat API",
    description="Agentic HR Chat API with LangGraph, hybrid pgvector search, and OpenRouter.",
    version="0.5.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check() -> HealthResponse:
    """Return service health and knowledge-base readiness."""
    return HealthResponse(
        status="ok",
        knowledge_base_ready=count_documents() > 0,
    )


@app.post("/api/chat", response_model=ChatResponse, tags=["chat"])
def chat(request: ChatRequest) -> ChatResponse:
    """Process a user chat message and return an assistant reply."""
    return generate_reply(
        message=request.message,
        history=request.history,
        thread_id=request.thread_id,
    )
