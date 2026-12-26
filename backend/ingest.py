"""Ingest markdown files from data/knowledge-base into Supabase pgvector."""

import re
from pathlib import Path
from dotenv import load_dotenv

from backend.embeddings import embed_texts
from backend.vector_store import replace_documents

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_BASE_DIR = PROJECT_ROOT / "data" / "knowledge-base"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

# --- Previous Recursive Character Splitting Strategy (commented out) ---
# RECURSIVE_SEPARATORS = ("\n## ", "\n### ", "\n\n", "\n", ". ", " ", "")
#
#
# def _merge_splits(splits: list[str], separator: str, chunk_size: int, overlap: int) -> list[str]:
#     """Merge small splits into chunks up to chunk_size with overlap."""
#     chunks: list[str] = []
#     current: list[str] = []
#     current_len = 0
#     sep_len = len(separator)
#
#     for piece in splits:
#         piece_len = len(piece)
#         added_len = piece_len + (sep_len if current else 0)
#
#         if current and current_len + added_len > chunk_size:
#             chunk = separator.join(current).strip()
#             if chunk:
#                 chunks.append(chunk)
#
#             while current and current_len > overlap:
#                 removed = current.pop(0)
#                 current_len -= len(removed) + (sep_len if current else 0)
#
#         current.append(piece)
#         current_len += piece_len + (sep_len if len(current) > 1 else 0)
#
#     if current:
#         chunk = separator.join(current).strip()
#         if chunk:
#             chunks.append(chunk)
#
#     return chunks
#
#
# def split_text(
#     text: str,
#     chunk_size: int = CHUNK_SIZE,
#     overlap: int = CHUNK_OVERLAP,
#     separators: tuple[str, ...] = RECURSIVE_SEPARATORS,
# ) -> list[str]:
#     """Recursively split text using ordered separators, then merge with overlap."""
#     cleaned = text.strip()
#     if not cleaned:
#         return []
#     if len(cleaned) <= chunk_size:
#         return [cleaned]
#
#     separator = separators[-1]
#     remaining_separators: tuple[str, ...] = ()
#     for idx, sep in enumerate(separators):
#         if sep == "" or sep in cleaned:
#             separator = sep
#             remaining_separators = separators[idx + 1 :]
#             break
#
#     raw_splits = (
#         list(cleaned)
#         if separator == ""
#         else [s for s in cleaned.split(separator) if s.strip()]
#     )
#
#     good_splits: list[str] = []
#     final_chunks: list[str] = []
#
#     for split in raw_splits:
#         if len(split) <= chunk_size:
#             good_splits.append(split)
#             continue
#
#         if good_splits:
#             final_chunks.extend(_merge_splits(good_splits, separator, chunk_size, overlap))
#             good_splits = []
#
#         if remaining_separators:
#             final_chunks.extend(
#                 split_text(split, chunk_size=chunk_size, overlap=overlap, separators=remaining_separators)
#             )
#         else:
#             final_chunks.append(split[:chunk_size])
#
#     if good_splits:
#         final_chunks.extend(_merge_splits(good_splits, separator, chunk_size, overlap))
#
#     return final_chunks


HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _split_oversized_section(
    body: str,
    prefix: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Split an oversized markdown section on paragraph/line boundaries, keeping the header prefix."""
    full_text = f"{prefix}\n\n{body}".strip() if prefix else body.strip()
    if len(full_text) <= chunk_size:
        return [full_text]

    max_body = max(200, chunk_size - len(prefix) - 2) if prefix else chunk_size
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    if not paragraphs:
        return [full_text]

    sub_chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        # If a single paragraph exceeds max_body, fall back to line/char slicing.
        if len(para) > max_body:
            if current:
                joined = "\n\n".join(current)
                sub_chunks.append(f"{prefix}\n\n{joined}".strip() if prefix else joined)
                current = []
                current_len = 0
            start = 0
            step = max(1, max_body - overlap)
            while start < len(para):
                piece = para[start : start + max_body].strip()
                if piece:
                    sub_chunks.append(f"{prefix}\n\n{piece}".strip() if prefix else piece)
                if start + max_body >= len(para):
                    break
                start += step
            continue

        added = len(para) + (2 if current else 0)
        if current and current_len + added > max_body:
            joined = "\n\n".join(current)
            sub_chunks.append(f"{prefix}\n\n{joined}".strip() if prefix else joined)
            while current and current_len > overlap:
                removed = current.pop(0)
                current_len -= len(removed) + (2 if current else 0)

        current.append(para)
        current_len += len(para) + (2 if len(current) > 1 else 0)

    if current:
        joined = "\n\n".join(current)
        sub_chunks.append(f"{prefix}\n\n{joined}".strip() if prefix else joined)

    return sub_chunks


def split_markdown_by_structure(
    text: str,
    source_label: str = "",
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[dict[str, str]]:
    """Split markdown by heading structure while preserving heading hierarchy in each chunk."""
    lines = text.splitlines()
    heading_stack: list[tuple[int, str]] = []
    sections: list[tuple[str, str]] = []
    buffer: list[str] = []
    in_code_block = False

    def flush_section() -> None:
        body = "\n".join(buffer).strip()
        if body:
            section_path = " > ".join(title for _, title in heading_stack)
            sections.append((section_path, body))
        buffer.clear()

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_block = not in_code_block
            buffer.append(line)
            continue

        if not in_code_block:
            match = HEADING_RE.match(line)
            if match:
                flush_section()
                level = len(match.group(1))
                title = match.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                continue

        buffer.append(line)

    flush_section()

    if not sections and text.strip():
        sections.append(("", text.strip()))

    chunks: list[dict[str, str]] = []
    for section_path, body in sections:
        header_parts: list[str] = []
        if source_label:
            header_parts.append(f"Source: {source_label}")
        if section_path:
            header_parts.append(f"Section: {section_path}")
        prefix = "\n".join(header_parts)

        for chunk_text in _split_oversized_section(
            body=body,
            prefix=prefix,
            chunk_size=chunk_size,
            overlap=overlap,
        ):
            chunks.append({"content": chunk_text, "heading": section_path})

    return chunks


def load_and_chunk_documents(kb_dir: Path = KNOWLEDGE_BASE_DIR) -> list[dict]:
    """Read all .md files under data/knowledge-base and return structure-aware chunk records."""
    if not kb_dir.exists():
        raise FileNotFoundError(f"Knowledge base directory not found: {kb_dir}")

    records: list[dict] = []
    for md_path in sorted(kb_dir.rglob("*.md")):
        rel_path = md_path.relative_to(kb_dir)
        doc_type = rel_path.parts[0] if len(rel_path.parts) > 1 else "general"
        text = md_path.read_text(encoding="utf-8")

        structured_chunks = split_markdown_by_structure(text, source_label=str(rel_path))
        for idx, item in enumerate(structured_chunks):
            records.append(
                {
                    "source": str(rel_path),
                    "doc_type": doc_type,
                    "chunk_index": idx,
                    "content": item["content"],
                    "metadata": {
                        "source": str(rel_path),
                        "doc_type": doc_type,
                        "heading": item["heading"],
                    },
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
