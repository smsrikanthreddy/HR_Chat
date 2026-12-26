"""Supabase pgvector storage and similarity search with connection pooling."""

import json
import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from backend.embeddings import EMBEDDING_DIMENSIONS, embed_query
from backend.schemas import SourceDoc

TABLE_NAME = "hr_documents"

_pool: ConnectionPool | None = None


def get_database_url() -> str | None:
    """Return the configured Postgres/Supabase connection URI, if any."""
    return os.getenv("DATABASE_URL")


def get_pool() -> ConnectionPool:
    """Return a lazily initialized psycopg connection pool with pgvector registered."""
    global _pool
    if _pool is None:
        db_url = get_database_url()
        if not db_url:
            raise RuntimeError(
                "DATABASE_URL is not set. Add your Supabase Postgres URI to .env."
            )
        _pool = ConnectionPool(
            conninfo=db_url,
            min_size=1,
            max_size=5,
            configure=register_vector,
            check=ConnectionPool.check_connection,
            kwargs={"connect_timeout": 10, "prepare_threshold": None},
            open=True,
        )
    return _pool


def close_pool() -> None:
    """Close the global connection pool if open."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def get_connection(register: bool = True, connect_timeout: int = 10) -> Iterator[psycopg.Connection]:
    """Open a standalone psycopg connection (used for schema initialization)."""
    db_url = get_database_url()
    if not db_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Add your Supabase Postgres URI to .env."
        )
    with psycopg.connect(db_url, connect_timeout=connect_timeout, prepare_threshold=None) as conn:
        if register:
            register_vector(conn)
        yield conn


def init_schema() -> None:
    """Ensure pgvector extension, table, HNSW index, and RLS exist."""
    with get_connection(register=False) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    id BIGSERIAL PRIMARY KEY,
                    source TEXT NOT NULL,
                    doc_type TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                    embedding VECTOR({EMBEDDING_DIMENSIONS}) NOT NULL,
                    search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                f"""
                ALTER TABLE {TABLE_NAME}
                    ADD COLUMN IF NOT EXISTS search_vector TSVECTOR
                    GENERATED ALWAYS AS (to_tsvector('english', content)) STORED;
                """
            )
            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS {TABLE_NAME}_embedding_idx
                    ON {TABLE_NAME}
                    USING hnsw (embedding vector_cosine_ops);
                """
            )
            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS {TABLE_NAME}_search_vector_idx
                    ON {TABLE_NAME}
                    USING gin (search_vector);
                """
            )
            cur.execute(f"ALTER TABLE {TABLE_NAME} ENABLE ROW LEVEL SECURITY;")
            cur.execute(
                f"""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_policies
                        WHERE schemaname = 'public'
                          AND tablename = '{TABLE_NAME}'
                          AND policyname = 'Authenticated users can read {TABLE_NAME}'
                    ) THEN
                        CREATE POLICY "Authenticated users can read {TABLE_NAME}"
                            ON {TABLE_NAME}
                            FOR SELECT
                            TO authenticated
                            USING (true);
                    END IF;
                END $$;
                """
            )
        conn.commit()


def replace_documents(rows: list[dict]) -> int:
    """Clear existing rows and insert new document chunks with embeddings."""
    init_schema()
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE TABLE {TABLE_NAME} RESTART IDENTITY;")
            cur.executemany(
                f"""
                INSERT INTO {TABLE_NAME}
                    (source, doc_type, chunk_index, content, metadata, embedding)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s);
                """,
                [
                    (
                        r["source"],
                        r["doc_type"],
                        r["chunk_index"],
                        r["content"],
                        json.dumps(r["metadata"]),
                        r["embedding"],
                    )
                    for r in rows
                ],
            )
        conn.commit()
    return len(rows)


def count_documents() -> int:
    """Return number of indexed chunks, or 0 if unconfigured/unreachable."""
    if not get_database_url():
        return 0
    try:
        with get_pool().connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_schema = 'public' AND table_name = %s
                    );
                    """,
                    (TABLE_NAME,),
                )
                exists = cur.fetchone()[0]
                if not exists:
                    return 0
                cur.execute(f"SELECT COUNT(*) FROM {TABLE_NAME};")
                return int(cur.fetchone()[0])
    except psycopg.Error:
        return 0


def search_similar(query: str, top_k: int = 5, doc_type: str | None = None) -> list[SourceDoc]:
    """Retrieve the top-k most similar chunks from Supabase pgvector."""
    if not get_database_url():
        return []
    query_vec = embed_query(query)
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            if doc_type:
                cur.execute(
                    f"""
                    SELECT source, content, 1 - (embedding <=> %s::vector) AS score
                    FROM {TABLE_NAME}
                    WHERE doc_type = %s
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s;
                    """,
                    (query_vec, doc_type, query_vec, top_k),
                )
            else:
                cur.execute(
                    f"""
                    SELECT source, content, 1 - (embedding <=> %s::vector) AS score
                    FROM {TABLE_NAME}
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s;
                    """,
                    (query_vec, query_vec, top_k),
                )
            results = cur.fetchall()
    return [
        SourceDoc(source=row[0], snippet=row[1], score=float(row[2]))
        for row in results
    ]


def hybrid_search(
    query: str,
    doc_type: str | None = None,
    top_k: int = 5,
    candidate_k: int = 20,
    rrf_k: int = 60,
) -> list[SourceDoc]:
    """Combine pgvector cosine similarity and Postgres tsvector search using Reciprocal Rank Fusion."""
    if not get_database_url():
        return []
    query_vec = embed_query(query)
    where_clause = "WHERE doc_type = %s" if doc_type else ""
    params_vec: list = [query_vec]
    if doc_type:
        params_vec.append(doc_type)
    params_vec.extend([query_vec, candidate_k])

    fts_filter = "AND doc_type = %s" if doc_type else ""
    params_fts: list = [query]
    if doc_type:
        params_fts.append(doc_type)
    params_fts.extend([query, query, candidate_k])

    sql = f"""
        WITH vec_matches AS (
            SELECT
                id,
                source,
                content,
                1 - (embedding <=> %s::vector) AS cosine_score,
                ROW_NUMBER() OVER (ORDER BY embedding <=> %s::vector) AS rank_vec
            FROM {TABLE_NAME}
            {where_clause}
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        ),
        fts_matches AS (
            SELECT
                id,
                source,
                content,
                ROW_NUMBER() OVER (
                    ORDER BY ts_rank_cd(search_vector, websearch_to_tsquery('english', %s)) DESC
                ) AS rank_fts
            FROM {TABLE_NAME}
            WHERE search_vector @@ websearch_to_tsquery('english', %s)
            {fts_filter}
            LIMIT %s
        )
        SELECT
            COALESCE(v.source, f.source) AS source,
            COALESCE(v.content, f.content) AS content,
            (
                COALESCE(1.0 / (%s + v.rank_vec), 0.0) +
                COALESCE(1.0 / (%s + f.rank_fts), 0.0)
            ) AS rrf_score
        FROM vec_matches v
        FULL OUTER JOIN fts_matches f ON v.id = f.id
        ORDER BY rrf_score DESC
        LIMIT %s;
    """
    params: list = [query_vec]
    if doc_type:
        params.append(doc_type)
    params.extend([query_vec, candidate_k, query, query])
    if doc_type:
        params.append(doc_type)
    params.extend([candidate_k, rrf_k, rrf_k, top_k])

    try:
        with get_pool().connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                results = cur.fetchall()
    except psycopg.Error:
        # Fallback cleanly if search_vector column has not been migrated yet.
        return search_similar(query=query, top_k=top_k, doc_type=doc_type)

    return [
        SourceDoc(source=row[0], snippet=row[1], score=float(row[2]))
        for row in results
    ]


def get_parent_document(source: str) -> str:
    """Return the full concatenated content of a document by its relative source path."""
    if not get_database_url():
        return ""
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT content
                FROM {TABLE_NAME}
                WHERE source = %s
                ORDER BY chunk_index ASC;
                """,
                (source,),
            )
            rows = cur.fetchall()
    if not rows:
        return ""
    return "\n\n---\n\n".join(row[0] for row in rows)


def list_documents(doc_type: str | None = None, name_contains: str | None = None) -> list[dict[str, str]]:
    """List distinct knowledge-base documents, optionally filtered by doc_type or substring."""
    if not get_database_url():
        return []
    clauses: list[str] = []
    params: list[str] = []
    if doc_type:
        clauses.append("doc_type = %s")
        params.append(doc_type)
    if name_contains:
        clauses.append("source ILIKE %s")
        params.append(f"%{name_contains}%")
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT DISTINCT source, doc_type
                FROM {TABLE_NAME}
                {where_sql}
                ORDER BY doc_type, source;
                """,
                tuple(params),
            )
            rows = cur.fetchall()
    return [{"source": row[0], "doc_type": row[1]} for row in rows]


def query_kb_summary(query_type: str, doc_type: str | None = None) -> dict:
    """Execute safe, whitelisted read-only aggregate queries over hr_documents."""
    if not get_database_url():
        return {"error": "DATABASE_URL is not configured."}

    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            if query_type == "count_by_doc_type":
                cur.execute(
                    f"""
                    SELECT doc_type, COUNT(DISTINCT source) AS doc_count, COUNT(*) AS chunk_count
                    FROM {TABLE_NAME}
                    GROUP BY doc_type
                    ORDER BY doc_type;
                    """
                )
                return {
                    "query_type": query_type,
                    "results": [
                        {"doc_type": r[0], "documents": int(r[1]), "chunks": int(r[2])}
                        for r in cur.fetchall()
                    ],
                }
            if query_type == "count_chunks":
                if doc_type:
                    cur.execute(
                        f"SELECT COUNT(*) FROM {TABLE_NAME} WHERE doc_type = %s;",
                        (doc_type,),
                    )
                else:
                    cur.execute(f"SELECT COUNT(*) FROM {TABLE_NAME};")
                return {
                    "query_type": query_type,
                    "doc_type": doc_type,
                    "chunks": int(cur.fetchone()[0]),
                }
            if query_type == "list_sources":
                docs = list_documents(doc_type=doc_type)
                return {
                    "query_type": query_type,
                    "doc_type": doc_type,
                    "count": len(docs),
                    "sources": [d["source"] for d in docs],
                }

    return {"error": f"Unsupported query_type: {query_type}"}
