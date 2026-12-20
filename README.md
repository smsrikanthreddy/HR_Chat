# HR_Chat

Chat interface built with **Streamlit** (frontend), **FastAPI** (backend), **all-MiniLM-L6-v2** local embeddings, **Supabase pgvector**, and **Supabase Auth**.

## Project Structure

```text
HR_Chat/
├── backend/
│   ├── __init__.py
│   ├── main.py          # FastAPI app (/health, /api/auth/*, protected /api/chat)
│   ├── auth.py          # Supabase Auth & JWT get_claims() verification dependency
│   ├── schemas.py       # Pydantic request/response models
│   ├── embeddings.py    # all-MiniLM-L6-v2 embedding helper (384 dims)
│   ├── vector_store.py  # Supabase pgvector schema, RLS & similarity search
│   ├── ingest.py        # Chunks & embeds data/knowledge-base into Supabase
│   └── chat_service.py  # Retrieval-backed chat service
├── frontend/
│   └── app.py           # Streamlit chat UI with Sign In / Sign Up gate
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
   - `SUPABASE_URL` — Supabase Project URL (**Project Settings → API**)
   - `SUPABASE_KEY` — Supabase Publishable (`sb_publishable_...`) or legacy `anon` key (**Project Settings → API**). Do **not** use `service_role` / secret keys.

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
