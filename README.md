# HR_Chat

Chat interface built with **Streamlit** (frontend), **FastAPI** (backend), **all-MiniLM-L6-v2** local embeddings, **Supabase pgvector**, and the **OpenCode inference API** (`deepseek-v4.1-flash-free`) for answer synthesis.

## Project Structure

```text
HR_Chat/
├── backend/
│   ├── __init__.py
│   ├── main.py          # FastAPI app (/health, /api/chat) with startup preload
│   ├── schemas.py       # Pydantic request/response models
│   ├── embeddings.py    # all-MiniLM-L6-v2 embedding helper (384 dims)
│   ├── vector_store.py  # Supabase pgvector schema, connection pool & similarity search
│   ├── ingest.py        # Chunks & embeds data/knowledge-base into Supabase
│   ├── llm.py           # OpenCode inference API client (chat completions)
│   └── chat_service.py  # Retrieval-backed chat service (excerpts -> LLM answer)
├── frontend/
│   └── app.py           # Streamlit chat UI
├── sql/
│   └── init_pgvector.sql
├── data/
│   └── knowledge-base/  # Source markdown documents
├── .env.example
└── requirements.txt
```

## Setup

1. **Create and activate a virtual environment, then install dependencies:**
   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure Supabase:**
   ```sh
   cp .env.example .env
   ```
   Edit `.env` and set:
   - `DATABASE_URL` — Supabase Postgres URI (**Project Settings → Database → Connection string → URI**)
   - `OPENCODE_API_KEY` — OpenCode Console API key (`oc_sk_...`) from **https://opencode.ai/console → API keys**
   - `LLM_MODEL` — model used for answer synthesis (default `deepseek-v4.1-flash-free`)

3. **Ingest `data/knowledge-base` into Supabase pgvector:**
   ```sh
   python -m backend.ingest
   ```
   *(Automatically enables `vector`, creates `hr_documents` + HNSW index + RLS policies, chunks `.md` files, and stores 384-d `all-MiniLM-L6-v2` embeddings.)*

## Running Locally

1. **Start the FastAPI backend:**
   ```sh
   uvicorn backend.main:app --reload --port 8000
   ```
   API docs will be available at http://localhost:8000/docs.

2. **Start the Streamlit frontend** (in a second terminal):
   ```sh
   streamlit run frontend/app.py
   ```
   The UI will open at http://localhost:8501.

## Deployment (Google Cloud Run)

Deploy as two separate Cloud Run services (`hr-chat-backend` + `hr-chat-frontend`) in `us-central1` (free-tier eligible).

### 1. Enable APIs & create Artifact Registry repo (one-time)
```sh
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

gcloud artifacts repositories create hr-chat \
  --repository-format=docker \
  --location=us-central1
```

### 2. Build & deploy the FastAPI backend (`hr-chat-backend`)
```sh
PROJECT_ID=$(gcloud config get-value project)

gcloud builds submit \
  --region=us-central1 \
  --config=cloudbuild.backend.yaml \
  --substitutions=_IMAGE=us-central1-docker.pkg.dev/$PROJECT_ID/hr-chat/backend:latest .

set -a && source .env && set +a

gcloud run deploy hr-chat-backend \
  --image=us-central1-docker.pkg.dev/$PROJECT_ID/hr-chat/backend:latest \
  --region=us-central1 \
  --platform=managed \
  --allow-unauthenticated \
  --memory=1Gi \
  --cpu=1 \
  --cpu-boost \
  --min-instances=0 \
  --max-instances=2 \
  --set-env-vars="DATABASE_URL=$DATABASE_URL,EMBEDDING_MODEL=all-MiniLM-L6-v2,OPENCODE_API_KEY=$OPENCODE_API_KEY,LLM_MODEL=deepseek-v4.1-flash-free"
```
Copy the **Service URL** printed at the end (e.g., `https://hr-chat-backend-xxxx-uc.a.run.app`).

### 3. Build & deploy the Streamlit frontend (`hr-chat-frontend`)
```sh
PROJECT_ID=$(gcloud config get-value project)

gcloud builds submit \
  --region=us-central1 \
  --config=cloudbuild.frontend.yaml \
  --substitutions=_IMAGE=us-central1-docker.pkg.dev/$PROJECT_ID/hr-chat/frontend:latest .

gcloud run deploy hr-chat-frontend \
  --image=us-central1-docker.pkg.dev/$PROJECT_ID/hr-chat/frontend:latest \
  --region=us-central1 \
  --platform=managed \
  --allow-unauthenticated \
  --memory=512Mi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=2 \
  --set-env-vars="BACKEND_URL=<PASTE_BACKEND_SERVICE_URL_HERE>"
```

### 4. Restrict access to invited users
In **Supabase Dashboard → Authentication → Sign In / Providers → Email** (or **Authentication → Settings**), disable **Allow new users to sign up**, then invite/create only your intended user accounts under **Authentication → Users**.
