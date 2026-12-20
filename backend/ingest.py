"""Ingest markdown files from data/knowledge-base into Supabase pgvector."""

from pathlib import Path
from dotenv import load_dotenv

from backend.embeddings import embed_texts
from backend.vector_store import replace_documents

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_BASE_DIR = PROJECT_ROOT / "data" / "knowledge-base"
CHUNK_SIZE = 500
CHUNK_OVERLAP = 200


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into overlapping character chunks, preferring paragraph/line boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    step_floor = max(1, chunk_size - overlap)

    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        if end < len(cleaned):
            split_at = cleaned.rfind("\n\n", start, end)
            if split_at == -1:
                split_at = cleaned.rfind("\n", start, end)
            if split_at == -1:
                split_at = cleaned.rfind(" ", start, end)
            if split_at > start + step_floor // 2:
                end = split_at

        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)

    return chunks


def load_and_chunk_documents(kb_dir: Path = KNOWLEDGE_BASE_DIR) -> list[dict]:
    """Read all .md files under data/knowledge-base and return chunk records."""
    if not kb_dir.exists():
        raise FileNotFoundError(f"Knowledge base directory not found: {kb_dir}")

    records: list[dict] = []
    for md_path in sorted(kb_dir.rglob("*.md")):
        rel_path = md_path.relative_to(kb_dir)
        doc_type = rel_path.parts[0] if len(rel_path.parts) > 1 else "general"
        text = md_path.read_text(encoding="utf-8")

        for idx, chunk in enumerate(split_text(text)):
            records.append(
                {
                    "source": str(rel_path),
                    "doc_type": doc_type,
                    "chunk_index": idx,
                    "content": chunk,
                    "metadata": {"source": str(rel_path), "doc_type": doc_type},
                }
            )
    return records


def ingest() -> int:
    """Embed knowledge-base chunks and store them in Supabase pgvector."""
    load_dotenv(override=True)
    records = load_and_chunk_documents()
    if not records:
        print("No markdown documents found to ingest.")
        return 0

    print(f"Embedding {len(records)} chunks using all-MiniLM-L6-v2...")
    vectors = embed_texts([r["content"] for r in records])
    for record, vector in zip(records, vectors):
        record["embedding"] = vector

    inserted = replace_documents(records)
    print(f"Inserted {inserted} chunks into Supabase pgvector.")
    return inserted


if __name__ == "__main__":
    ingest()
