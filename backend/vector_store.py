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
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS {TABLE_NAME}_embedding_idx
                    ON {TABLE_NAME}
                    USING hnsw (embedding vector_cosine_ops);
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


def search_similar(query: str, top_k: int = 5) -> list[SourceDoc]:
    """Retrieve the top-k most similar chunks from Supabase pgvector."""
    if not get_database_url():
        return []
    query_vec = embed_query(query)
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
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
