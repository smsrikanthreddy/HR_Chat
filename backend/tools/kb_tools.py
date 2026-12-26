"""Typed LangChain @tool wrappers over backend/vector_store.py."""

import json
from typing import Literal

from langchain_core.tools import tool

from backend.vector_store import (
    get_parent_document as _get_parent_document,
    hybrid_search as _hybrid_search,
    list_documents as _list_documents,
    query_kb_summary as _query_kb_summary,
)

DocType = Literal["company", "employees", "products", "contracts"]


@tool
def hybrid_search_kb(
    query: str,
    doc_type: DocType | None = None,
    top_k: int = 5,
) -> str:
    """Search the Insurellm HR & company knowledge base using hybrid semantic + keyword search (RRF).

    Use `doc_type` to narrow results when appropriate:
    - "company": overview, history, culture, careers, open roles
    - "employees": HR records, salaries, job titles, performance reviews
    - "products": product summaries, features, pricing, roadmaps
    - "contracts": client contracts, terms, pricing, renewal dates
    """
    docs = _hybrid_search(query=query, doc_type=doc_type, top_k=min(max(top_k, 1), 10))
    return json.dumps(
        [
            {"source": d.source, "score": round(d.score or 0.0, 4), "snippet": d.snippet}
            for d in docs
        ],
        ensure_ascii=False,
    )


@tool
def get_full_document(source: str) -> str:
    """Fetch the complete text of a knowledge-base document given its exact relative `source` path.

    Example: "employees/Alex Chen.md" or "contracts/Contract with GreenField Holdings for Markellm.md".
    Use this when a question spans multiple sections of the same document.
    """
    content = _get_parent_document(source=source)
    if not content:
        return json.dumps({"source": source, "found": False, "content": ""})
    return json.dumps({"source": source, "found": True, "content": content}, ensure_ascii=False)


@tool
def list_kb_documents(
    doc_type: DocType | None = None,
    name_contains: str | None = None,
) -> str:
    """List distinct document filenames in the knowledge base, optionally filtered by `doc_type` or substring.

    Useful for exact entity lookups, disambiguating similar names (e.g. Alex Chen vs Alex Harper),
    or counting how many contracts exist for a given product.
    """
    docs = _list_documents(doc_type=doc_type, name_contains=name_contains)
    return json.dumps({"count": len(docs), "documents": docs}, ensure_ascii=False)


@tool
def get_kb_summary(
    query_type: Literal["count_by_doc_type", "count_chunks", "list_sources"],
    doc_type: DocType | None = None,
) -> str:
    """Run a safe, read-only aggregate query over the knowledge base index.

    - "count_by_doc_type": document and chunk counts grouped by folder
    - "count_chunks": total indexed chunks (optionally filtered by doc_type)
    - "list_sources": all document paths (optionally filtered by doc_type)
    """
    return json.dumps(_query_kb_summary(query_type=query_type, doc_type=doc_type), ensure_ascii=False)


KB_TOOLS = [
    hybrid_search_kb,
    get_full_document,
    list_kb_documents,
    get_kb_summary,
]
