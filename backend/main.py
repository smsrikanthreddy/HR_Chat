"""FastAPI application entrypoint for HR Chat."""

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.auth import (
    get_current_user,
    is_auth_configured,
    refresh_user_session,
    sign_in_user,
    sign_up_user,
)
from backend.chat_service import generate_reply
from backend.schemas import (
    AuthCredentials,
    AuthResponse,
    AuthenticatedUser,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    RefreshRequest,
)
from backend.vector_store import count_documents

load_dotenv(override=True)

app = FastAPI(
    title="HR Chat API",
    description="Backend API for HR Chat with Supabase Auth and pgvector.",
    version="0.3.0",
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
    """Return service health, knowledge-base readiness, and auth status."""
    return HealthResponse(
        status="ok",
        knowledge_base_ready=count_documents() > 0,
        auth_configured=is_auth_configured(),
    )


@app.post("/api/auth/signup", response_model=AuthResponse, tags=["auth"])
def signup(payload: AuthCredentials) -> AuthResponse:
    """Register a new user account via Supabase Auth."""
    return sign_up_user(email=payload.email, password=payload.password)


@app.post("/api/auth/login", response_model=AuthResponse, tags=["auth"])
def login(payload: AuthCredentials) -> AuthResponse:
    """Sign in with email and password to obtain a Bearer JWT."""
    return sign_in_user(email=payload.email, password=payload.password)


@app.post("/api/auth/refresh", response_model=AuthResponse, tags=["auth"])
def refresh(payload: RefreshRequest) -> AuthResponse:
    """Refresh an expired access token."""
    return refresh_user_session(refresh_token=payload.refresh_token)


@app.get("/api/auth/me", response_model=AuthenticatedUser, tags=["auth"])
def me(current_user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Return the currently authenticated user (protected route)."""
    return current_user


@app.post("/api/chat", response_model=ChatResponse, tags=["chat"])
def chat(
    request: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ChatResponse:
    """Process a user chat message (protected route)."""
    return generate_reply(message=request.message, history=request.history)
