"""
Thin tool wrappers that the agent calls.

You implement the functions in this file. They are deliberately small — each one
adapts a piece of GIVEN infrastructure (retrieval_tools, the vector store, the
PubMed action) into the shape the agent expects.

    Part 1.1  ->  tool_retrieve_internal
    Part 1.2  ->  tool_evaluate_retrieval
    Part 1.3  ->  llm_rerank_docs
    Part 3.1  ->  tool_fetch_live

A "doc" is the dict shape produced by retrieve_internal(), i.e.:
    {"id": "PMID:123", "distance": 0.31, "metadata": {"pmid": "123", "year": 2023, ...}, "text": "..."}
"""
from __future__ import annotations

import os
from typing import List, Dict, Any

# GIVEN infrastructure — do not reimplement these; wrap them.
from .retrieval_tools import retrieve_internal, evaluate_retrieval, _to_similarity
from .vectorstore import get_vs
from .config import load_settings
from .llm_utils import embed, chat_json
from .schema import RerankResponse
from .ls_action_space.action_space import query_pubmed, extract_pdf_content

settings = load_settings()


# ---------------------------------------------------------------------------
# Part 1 — Internal retrieval + confidence
# ---------------------------------------------------------------------------

def tool_retrieve_internal(query: str, k: int | None = None) -> List[Dict[str, Any]]:
    """Part 1.1 — Retrieve the top-k documents for `query` from the internal store.

    This is a thin wrapper over `retrieve_internal(query, k)`.
    Fall back to `settings.k` when `k` is not provided.

    Returns: a list of doc dicts (see module docstring for the shape).
    """
    resolved_k = k if (k is not None and k >= 1) else settings.k
    return retrieve_internal(query, k=resolved_k)


def tool_evaluate_retrieval(query: str, docs: List[Dict[str, Any]]) -> float:
    """Part 1.2 — Score how confident we are in `docs` for `query`, in [0, 1].

    This is a thin wrapper over `evaluate_retrieval(query, docs)`. The agent
    compares the returned scalar against tau to decide whether to fall back to
    a live fetch.
    """
    return float(evaluate_retrieval(query, docs))


def llm_rerank_docs(query: str, docs: List[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    """Part 1.3 — Reorder `docs` by relevance to `query`, returning the best `top_k`.

    Honors the strict invariant that the output is a reordered SUBSET of the input
    `docs` (never introducing new documents), so the downstream PMID whitelist stays valid.
    """
    if not docs or top_k <= 0:
        return []

    limit = min(top_k, len(docs))
    doc_by_id = {d["id"]: d for d in docs if d.get("id")}
    sim_sorted = sorted(
        docs,
        key=lambda d: _to_similarity(d.get("distance")),
        reverse=True,
    )

    compact_items = []
    for d in sim_sorted:
        meta = d.get("metadata") or {}
        compact_items.append({
            "id": d.get("id"),
            "pmid": str(meta.get("pmid") or ""),
            "year": int(meta.get("year") or 0),
            "similarity": round(_to_similarity(d.get("distance")), 4),
            "snippet": (d.get("text") or "").replace("\n", " ")[:400],
        })

    system = (
        "You are a biomedical literature reranker for drug repurposing. "
        "Given a target disease and retrieved PubMed snippets, rank the document IDs "
        "from most relevant to least relevant for identifying specific repurposable drugs, "
        "mechanistic hypotheses, and clinical/preclinical evidence. "
        "Return JSON matching {\"ordered_ids\": [\"...\"]} using ONLY IDs from the input."
    )
    user = str({
        "disease": query,
        "docs": compact_items,
        "schema": {"ordered_ids": ["id1", "id2"]},
    })

    try:
        raw = chat_json(system, user, temperature=0.0, max_retries=1)
        parsed = RerankResponse.model_validate(raw)
        seen = set()
        reranked: List[Dict[str, Any]] = []
        for doc_id in parsed.ordered_ids:
            if doc_id in doc_by_id and doc_id not in seen:
                reranked.append(doc_by_id[doc_id])
                seen.add(doc_id)
        for d in sim_sorted:
            if d.get("id") not in seen:
                reranked.append(d)
                seen.add(d.get("id"))
        return reranked[:limit]
    except Exception:
        return sim_sorted[:limit]


# ---------------------------------------------------------------------------
# Part 3 — Live fetch + upsert (fallback path)
# ---------------------------------------------------------------------------

def _sync_entrez_email() -> None:
    """Ensure Bio.Entrez uses the configured email even if action_space was imported early."""
    email = settings.email or os.getenv("ENTREZ_EMAIL") or "mediscout-research@example.org"
    os.environ["ENTREZ_EMAIL"] = email
    try:
        from Bio import Entrez
        Entrez.email = email
    except Exception:
        pass


def _chunk_text(text: str, max_chars: int = 1600) -> List[str]:
    """Split long text into bounded chunks (~1600 chars) on whitespace boundaries."""
    t = text.strip()
    if len(t) <= max_chars:
        return [t] if t else []
    chunks: List[str] = []
    start = 0
    while start < len(t):
        end = min(len(t), start + max_chars)
        if end < len(t):
            split_at = t.rfind(" ", start + max_chars // 2, end)
            if split_at > start:
                end = split_at
        part = t[start:end].strip()
        if part:
            chunks.append(part)
        start = end
    return chunks


def tool_fetch_live(query: str, n: int | None = None, full_text: bool = False) -> int:
    """Part 3.1 — Fetch live literature and grow the vector store (the fallback path).

    Pulls up to `n` records via `query_pubmed` (default `settings.live_fetch_n`),
    optionally enriches with `extract_pdf_content` (best-effort), embeds with `embed()`,
    and upserts into ChromaDB with PMIDs in metadata.

    Returns: the number of unique PubMed articles upserted (0 if PubMed returned nothing).
    """
    _sync_entrez_email()
    target_n = n if (n is not None and n >= 1) else settings.live_fetch_n

    # Prefer repurposing-focused hits first, then top up with broad disease query if needed
    focused_query = f'{query} AND ("drug repurposing" OR "drug repositioning" OR therapeutic)'
    articles: List[Dict[str, Any]] = []
    seen_pmids: set[str] = set()

    for q in (focused_query, query):
        if len(articles) >= target_n:
            break
        try:
            fetched = query_pubmed(q, max_results=target_n, include_mesh=True)
        except Exception:
            fetched = []
        for art in fetched:
            pmid = str(art.get("pmid") or "").strip()
            if pmid and pmid not in seen_pmids:
                seen_pmids.add(pmid)
                articles.append(art)
                if len(articles) >= target_n:
                    break

    if not articles:
        return 0

    ids: List[str] = []
    documents: List[str] = []
    metadatas: List[Dict[str, Any]] = []
    upserted_articles = 0

    for art in articles:
        pmid = str(art.get("pmid") or "").strip()
        title = str(art.get("title") or "").strip()
        abstract = str(art.get("abstract") or "").strip()
        if not pmid or (not title and not abstract):
            continue

        body = f"{title}\n\n{abstract}".strip() if title and abstract else (title or abstract)

        if full_text and art.get("doi"):
            try:
                pdf_res = extract_pdf_content(str(art["doi"]), max_pages=3)
                pdf_txt = (pdf_res or {}).get("text") or ""
                if pdf_txt:
                    body = f"{body}\n\n{pdf_txt[:2400]}"
            except Exception:
                pass

        year_val = 0
        try:
            year_val = int(art.get("year") or 0)
        except Exception:
            year_val = 0

        mesh_terms = art.get("mesh_terms") or []
        mesh_str = ",".join(str(m).strip() for m in mesh_terms if str(m).strip())

        meta: Dict[str, Any] = {
            "pmid": pmid,
            "year": year_val,
            "mesh": mesh_str,
            "title": title[:500],
            "source": "pubmed_live",
        }
        if art.get("doi"):
            meta["doi"] = str(art["doi"])

        chunks = _chunk_text(body)
        if not chunks:
            continue

        upserted_articles += 1
        for idx, chunk in enumerate(chunks):
            ids.append(f"PMID:{pmid}#c{idx}")
            documents.append(chunk)
            metadatas.append(dict(meta))

    if not ids:
        return 0

    embeddings = embed(documents)
    col = get_vs(settings.chroma_path, settings.collection)
    col.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )
    return upserted_articles
