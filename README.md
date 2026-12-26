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


## Strategy Decision: Chunking (`backend/ingest.py`)

We evaluated three chunking strategies for `data/knowledge-base/*.md` and chose **Structure-Aware Markdown Chunking**.

| Dimension | 1. Fixed-Size Chunking | 2. Recursive Character Splitting | 3. Structure-Aware Chunking (Chosen) |
| :--- | :--- | :--- | :--- |
| **Chunk boundary** | Hard character budget (`500` chars, `200` overlap), looking back for `\n\n`, `\n`, or `" "` | Ordered separators (`\n## `, `\n### `, `\n\n`, `\n`, `. `, `" "`, `""`) up to `1000` chars (`200` overlap) | Parses Markdown `#`–`######` headings (ignoring `#` inside code blocks) to split by logical section |
| **Section awareness** | None — cuts mid-section or merges unrelated sections | Partial — splits on headings, but merges adjacent sections together up to `1000` chars | Full — each section is its own unit; only oversized sections (`> 1000` chars) split further on `\n\n` |
| **Context / identity** | Lost after chunk 0 (no filename or heading attached) | Lost after chunk 0 unless the heading stayed at the top of the chunk | Preserved on **every** chunk via `Source:` and `Section:` heading breadcrumb |
| **Metadata** | `source`, `doc_type` | `source`, `doc_type` | `source`, `doc_type`, `heading` |

### Why Structure-Aware Wins on This Knowledge Base

Using `employees/Alex Chen.md` as an example for the query *"What was Alex Chen's salary in 2023?"*:

- **Fixed-Size (`500` chars):** `## Compensation History` near the end of the file lands in a later chunk without `# Alex Chen` or the section title, weakening `all-MiniLM-L6-v2` semantic matching.
- **Recursive Character (`1000` chars):** Still drops the top-level `# Alex Chen` heading on later chunks and merges adjacent sections (e.g., `Annual Performance History` + `Compensation History` + `Other HR Notes`), diluting the embedding vector.
- **Structure-Aware (`split_markdown_by_structure`):** Tracks the heading stack and prefixes every chunk with its document path and section breadcrumb:
  ```text
  Source: employees/Alex Chen.md
  Section: HR Record > Alex Chen > Compensation History
  ```
  Every chunk stays self-identifying for vector retrieval and clean for LLM synthesis. Oversized sections (`> 1000` chars) are split on paragraph boundaries (`200`-char overlap) while repeating the `Source:` and `Section:` header on each piece.

## Strategy Next Step

Recommended retrieval improvements tailored to `data/knowledge-base` (`company/`, `products/`, `employees/`, `contracts/`):

1. **Hybrid Search (`pgvector` + Postgres `tsvector`):** Combine semantic similarity (`all-MiniLM-L6-v2`) with full-text keyword matching via Reciprocal Rank Fusion so exact names (e.g., `Alex Chen.md` vs. `Alex Harper.md` vs. `Alex Thomson.md`, or `Carllm` vs. `Claimllm`) are matched accurately.
2. **Parent-Document Retrieval:** Search at the structure-aware chunk level for precision, then pass the full parent `.md` file for the top 2–3 matched sources to the LLM so multi-section questions (e.g., `Summary` + `Compensation History`) never miss context.
3. **Metadata Filtering by `doc_type`:** Route or filter queries by `company`, `employees`, `products`, or `contracts` to prevent unrelated documents from crowding out the top results.
4. **Summary / Aggregation Indexing:** Maintain folder-level summary chunks (or prioritize `company/overview.md` and `company/about.md`) for count and list queries across employees, products, or contracts.
5. **Two-Stage Cross-Encoder Reranking:** Retrieve `top_k = 15` candidates from Supabase and rerank down to `top_k = 4–5` with a lightweight cross-encoder before calling the LLM.

**Priority:** Implement **Hybrid Search + Parent-Document Retrieval** in `backend/vector_store.py` first for the largest accuracy gain with minimal complexity.
