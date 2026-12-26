# Deployment Guide (Google Cloud Run)

## Files & Config

- **`Dockerfile.backend`** — Python slim image + CPU-only PyTorch + `requirements.backend.txt` + pre-cached `all-MiniLM-L6-v2` + `uvicorn` on `$PORT`.
- **`Dockerfile.frontend`** — lightweight Python slim image (`streamlit` + `httpx` only, no `torch`/`sentence-transformers`) + `streamlit run frontend/app.py --server.port $PORT --server.address 0.0.0.0`.
- **`.dockerignore`** — exclude `.venv`, `.env`, `.git`, `__pycache__`, `data/` (since data is already ingested into Supabase).
- **Secrets / Env Vars** (set in Cloud Run, never baked into Docker):
  - **Backend:** `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `EMBEDDING_MODEL=all-MiniLM-L6-v2`, `OPENCODE_API_KEY`, `LLM_MODEL=deepseek-v4.1-flash-free` (and optional `ALLOWED_EMAILS`).
  - **Frontend:** `BACKEND_URL` (the deployed backend Cloud Run URL).

## Deployment Steps (via `gcloud` CLI or Cloud Run MCP)

1. **Enable APIs:** `run.googleapis.com`, `cloudbuild.googleapis.com`, `artifactregistry.googleapis.com`.
2. **Create an Artifact Registry Docker repo** in `us-central1` (or your preferred free-tier region).
3. **Build & deploy `hr-chat-backend`** to Cloud Run with env vars/secrets.
4. **Copy the backend's `https://hr-chat-backend-....run.app` URL.**
5. **Build & deploy `hr-chat-frontend`** to Cloud Run with `BACKEND_URL` set to that backend URL.
6. **Verify:** Test login + chat from the public Streamlit URL, and verify unauthenticated `POST /api/chat` still returns `401`.
