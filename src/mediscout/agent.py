"""
The MediScout agent — a small stateful state machine that ties the pieces together:

    1) retrieve  ->  2) evaluate confidence  ->  3) live fetch & upsert (if < tau)
    ->  4) rerank  ->  5) extract candidates  ->  6) score & select  ->  7) synthesize brief

`run()` and `_allowed_pmids()` are GIVEN so the data flow is unambiguous.
"""
import json
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import List, Dict, Any, Set

from .config import load_settings
from .tools import (
    tool_retrieve_internal,
    tool_evaluate_retrieval,
    tool_fetch_live,
    llm_rerank_docs,
)
from . import extractor
from .extractor import llm_extract_candidates, _is_valid_drug_entity
from .scoring import score_from_features
from .reporting import brief_to_markdown
from .llm_utils import chat_json
from .vectorstore import get_vs
from .schema import (
    RepurposingBrief,
    CandidateDrug,
    EvidenceItem,
    CandidateEvidence,
    Narrative,
)

settings = load_settings()


# ---------- GIVEN helper (trivial plumbing) ----------

def _allowed_pmids(docs: List[Dict[str, Any]]) -> Set[str]:
    """Extract the set of valid PMIDs from a list of documents (the citation whitelist)."""
    return {
        str((d.get("metadata") or {}).get("pmid") or "").replace("PMID:", "")
        for d in docs if (d.get("metadata") or {}).get("pmid")
    }


def _safe_filename(name: str) -> str:
    """Convert a disease name into a filesystem-safe token (no spaces or '/')."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name.strip()).strip("_")
    return cleaned or "unknown"


def _recover_title_and_snippet(doc: Dict[str, Any]) -> tuple[str, str]:
    """Extract a clean title and abstract snippet, recovering #c0 title if doc is a #c1 chunk."""
    meta = doc.get("metadata") or {}
    pmid = str(meta.get("pmid") or "").replace("PMID:", "").strip()
    text = (doc.get("text") or "").strip()
    explicit_title = str(meta.get("title") or "").strip()

    doc_id = str(doc.get("id") or "")
    if not explicit_title and "#c0" not in doc_id and pmid:
        try:
            col = get_vs(settings.chroma_path, settings.collection)
            c0 = col.get(ids=[f"PMID:{pmid}#c0"], include=["documents", "metadatas"])
            c0_docs = c0.get("documents") or []
            if c0_docs and c0_docs[0]:
                first_line = str(c0_docs[0]).strip().split("\n", 1)[0].strip()
                if first_line:
                    explicit_title = first_line
        except Exception:
            pass

    parts = [p.strip() for p in text.split("\n\n", 1)]
    if explicit_title:
        title = explicit_title
        body = parts[1] if len(parts) > 1 else parts[0]
    elif len(parts) > 1 and len(parts[0]) <= 260:
        title = parts[0]
        body = parts[1]
    else:
        title = f"PubMed Record PMID:{pmid}" if pmid else "PubMed Record"
        body = text

    snippet = re.sub(r"\s+", " ", body).strip()
    if len(snippet) > 300:
        snippet = snippet[:297].rstrip() + "..."
    return title, snippet or title


# ---------- Helpers you implement (Part 6) ----------

def _pick_citations_for_drug(
    drug: str,
    docs: List[Dict[str, Any]],
    max_cites: int = 3,
    preferred_pmids: List[str] | None = None,
) -> List[EvidenceItem]:
    """Part 6.1 — Build up to `max_cites` `EvidenceItem` citations for `drug` from `docs`."""
    preferred_set = {str(p).replace("PMID:", "").strip() for p in (preferred_pmids or []) if p}
    drug_lower = drug.lower().strip()

    ranked_docs: List[tuple[int, Dict[str, Any]]] = []
    for d in docs:
        pmid = str((d.get("metadata") or {}).get("pmid") or "").replace("PMID:", "").strip()
        if not pmid:
            continue
        text_lower = (d.get("text") or "").lower()
        priority = 0
        if pmid in preferred_set:
            priority += 2
        if drug_lower and drug_lower in text_lower:
            priority += 1
        if priority > 0:
            ranked_docs.append((priority, d))

    ranked_docs.sort(key=lambda pair: pair[0], reverse=True)

    citations: List[EvidenceItem] = []
    seen_pmids: Set[str] = set()
    for _, d in ranked_docs:
        meta = d.get("metadata") or {}
        pmid = str(meta.get("pmid") or "").replace("PMID:", "").strip()
        if not pmid or pmid in seen_pmids:
            continue
        seen_pmids.add(pmid)

        title, snippet = _recover_title_and_snippet(d)
        try:
            year = int(meta.get("year") or 0)
        except Exception:
            year = 0

        citations.append(
            EvidenceItem(
                pmid=pmid,
                title=title,
                year=year,
                snippet=snippet,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            )
        )
        if len(citations) >= max_cites:
            break

    return citations


def llm_write_candidate_narrative(
    disease: str, drug: str, evidence_snippets: List[str]
) -> Dict[str, str]:
    """Part 6 — Write a concise, grounded narrative for one candidate.

    Returns {"mechanism_hypothesis": ..., "rationale": ...} grounded ONLY in `evidence_snippets`.
    """
    if not evidence_snippets:
        return {
            "mechanism_hypothesis": f"Mechanistic link for {drug} in {disease} not detailed in retrieved snippets.",
            "rationale": "Retrieved snippets mention this candidate without detailed study outcome metrics.",
        }

    system = (
        "You are a scientific medical writer. Summarize ONLY what is explicitly stated in the "
        "provided evidence snippets. Do NOT invent claims, trials, drugs, or numbers. "
        "Return strict JSON with keys 'mechanism_hypothesis' (<=2 lines) and 'rationale' (<=2 lines)."
    )
    user = str({
        "disease": disease,
        "drug": drug,
        "evidence_snippets": evidence_snippets[:5],
        "schema": {
            "mechanism_hypothesis": "Target/pathway linking drug to disease (<=2 lines)",
            "rationale": "Signal type, model/population, and direction of effect (<=2 lines)",
        },
    })

    try:
        raw = chat_json(system, user, temperature=0.1, max_retries=1)
        parsed = Narrative.model_validate(raw)
        return {
            "mechanism_hypothesis": parsed.mechanism_hypothesis.strip(),
            "rationale": parsed.rationale.strip(),
        }
    except Exception:
        return {
            "mechanism_hypothesis": f"Putative pathway modulation by {drug} in {disease} as reported in retrieved PubMed abstracts.",
            "rationale": evidence_snippets[0][:240],
        }


# ---------- The agent ----------

class MediScoutAgent:
    """A stateful agent that runs the drug-repurposing pipeline for one disease."""

    def __init__(self, disease: str):
        self.disease = disease
        self.trace: List[Dict[str, Any]] = []      # audit log; append one record per step
        self.docs: List[Dict[str, Any]] = []       # current retrieval cache
        self.reranked_docs: List[Dict[str, Any]] = []
        self.allowed_pmids: Set[str] = set()        # PMIDs allowed as citations
        self.brief: RepurposingBrief | None = None
        self.queries: List[str] = [disease]
        self._fallback_used: bool = False
        self._live_added_count: int = 0
        self._initial_conf: float = 0.0
        self._final_conf: float = 0.0

    def run(self) -> dict:
        """GIVEN: the full pipeline. Fills self.brief and self.trace, saves artifacts."""
        self._retrieve_and_augment()          # steps 1-3
        self._rerank_docs()                    # step 4

        extracted_candidates = self._extract_candidates()     # step 5
        top_candidates = self._score_candidates(extracted_candidates)  # step 6

        self._build_brief(top_candidates)      # step 7
        self._validate_and_save()

        return {"brief": self.brief, "trace": self.trace}

    # ----- step 1-3: retrieve, confidence-gate, (maybe) live fetch, re-query -----
    def _retrieve_and_augment(self):
        """Parts 1 & 3 — retrieve -> evaluate -> (if < tau) live fetch -> re-query."""
        t0 = time.perf_counter()
        docs = tool_retrieve_internal(self.disease, k=settings.k)
        self.trace.append({
            "step": "retrieve",
            "query": self.disease,
            "k": settings.k,
            "docs_count": len(docs),
            "pmids": sorted(_allowed_pmids(docs)),
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })

        t1 = time.perf_counter()
        conf = tool_evaluate_retrieval(self.disease, docs)
        self._initial_conf = conf
        self._final_conf = conf
        below_tau = conf < settings.tau
        self.trace.append({
            "step": "evaluate",
            "confidence": round(conf, 4),
            "tau": settings.tau,
            "below_tau": below_tau,
            "action": "live_fetch" if below_tau else "proceed_internal",
            "elapsed_s": round(time.perf_counter() - t1, 3),
        })

        if below_tau and settings.max_attempts >= 1:
            for attempt in range(1, settings.max_attempts + 1):
                col = get_vs(settings.chroma_path, settings.collection)
                count_before = col.count()

                t_fetch = time.perf_counter()
                added = tool_fetch_live(self.disease, n=settings.live_fetch_n)
                count_after = col.count()
                self._fallback_used = True
                self._live_added_count += added

                self.trace.append({
                    "step": "live_fetch",
                    "attempt": attempt,
                    "live_fetch_n": settings.live_fetch_n,
                    "articles_upserted": added,
                    "store_count_before": count_before,
                    "store_count_after": count_after,
                    "elapsed_s": round(time.perf_counter() - t_fetch, 3),
                })

                t_req = time.perf_counter()
                docs = tool_retrieve_internal(self.disease, k=settings.k)
                new_conf = tool_evaluate_retrieval(self.disease, docs)
                self._final_conf = new_conf

                self.trace.append({
                    "step": "requery",
                    "attempt": attempt,
                    "k": settings.k,
                    "docs_count": len(docs),
                    "conf_before": round(conf, 4),
                    "conf_after": round(new_conf, 4),
                    "confidence_delta": round(new_conf - conf, 4),
                    "pmids": sorted(_allowed_pmids(docs)),
                    "elapsed_s": round(time.perf_counter() - t_req, 3),
                })
                conf = new_conf
                if conf >= settings.tau:
                    break

        self.docs = docs

    # ----- step 4: rerank -----
    def _rerank_docs(self):
        """Part 1.3 — rerank the current docs and record which PMIDs become citable."""
        t0 = time.perf_counter()
        self.reranked_docs = llm_rerank_docs(self.disease, self.docs, top_k=settings.k)
        self.allowed_pmids = _allowed_pmids(self.reranked_docs)
        self.trace.append({
            "step": "rerank",
            "input_docs": len(self.docs),
            "output_docs": len(self.reranked_docs),
            "allowed_pmids_count": len(self.allowed_pmids),
            "allowed_pmids": sorted(self.allowed_pmids),
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })

    # ----- step 5: extract candidates -----
    def _extract_candidates(self) -> List[CandidateEvidence]:
        """Part 4 — run candidate extraction over the reranked docs."""
        t0 = time.perf_counter()
        raw_candidates = llm_extract_candidates(
            self.disease, self.reranked_docs, self.allowed_pmids
        )
        # Defense-in-depth entity and PMID filtering
        filtered: List[CandidateEvidence] = []
        for c in raw_candidates:
            if not _is_valid_drug_entity(c.normalized_name, c.entity_type):
                continue
            valid_pmids = [p for p in c.pmids if p in self.allowed_pmids]
            if not valid_pmids:
                continue
            filtered.append(c)

        self.trace.append({
            "step": "extract",
            "docs_inspected": len(self.reranked_docs),
            "candidates_validated": len(filtered),
            "extraction_stats": dict(extractor.last_extraction_stats),
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })
        return filtered

    # ----- step 6: score & select -----
    def _score_candidates(self, candidates: List[CandidateEvidence]) -> List[Dict[str, Any]]:
        """Part 5 — score every candidate deterministically, rank, and select top winners."""
        t0 = time.perf_counter()
        scored: List[Dict[str, Any]] = []
        for c in candidates:
            s = score_from_features(self.disease, c)
            scored.append({
                "drug_name": c.normalized_name or c.drug_name,
                "evidence_tier": c.evidence_tier,
                "score": s,
                "candidate": c,
            })

        scored.sort(
            key=lambda x: (-x["score"], -len(x["candidate"].pmids), x["drug_name"].lower())
        )
        selected = scored[:8]
        self.trace.append({
            "step": "score",
            "total_scored": len(scored),
            "selected_count": len(selected),
            "ranked_summary": [
                {"drug": x["drug_name"], "tier": x["evidence_tier"], "score": x["score"]}
                for x in selected
            ],
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })
        return selected

    # ----- step 7: synthesize the brief -----
    def _build_brief(self, top_candidates: List[Dict[str, Any]]):
        """Part 6.1 — assemble `self.brief` as a `RepurposingBrief`."""
        t0 = time.perf_counter()
        candidate_drugs: List[CandidateDrug] = []

        for entry in top_candidates:
            cand: CandidateEvidence = entry["candidate"]
            drug_name = entry["drug_name"]
            citations = _pick_citations_for_drug(
                drug_name,
                self.reranked_docs,
                max_cites=3,
                preferred_pmids=cand.pmids,
            )
            if not citations:
                continue

            snippets = [f"PMID:{c.pmid} ({c.year}): {c.title} — {c.snippet}" for c in citations]
            narrative = llm_write_candidate_narrative(self.disease, drug_name, snippets)

            candidate_drugs.append(
                CandidateDrug(
                    drug_name=drug_name,
                    mechanism_hypothesis=narrative["mechanism_hypothesis"],
                    rationale=narrative["rationale"],
                    evidence_level=cand.evidence_tier,
                    score=entry["score"],
                    citations=citations,
                )
            )

        if self._fallback_used:
            method_summary = (
                f"Retrieved top-{settings.k} ChromaDB abstracts (initial confidence {self._initial_conf:.3f} < tau={settings.tau}), "
                f"triggered live PubMed fetch (+{self._live_added_count} records upserted, re-query confidence {self._final_conf:.3f}), "
                f"LLM-reranked, extracted single-substance candidates, and scored deterministically."
            )
        else:
            method_summary = (
                f"Retrieved top-{settings.k} ChromaDB abstracts (confidence {self._initial_conf:.3f} >= tau={settings.tau}), "
                f"LLM-reranked, extracted single-substance candidates, and scored deterministically."
            )

        limitations = (
            "Research tooling only — NOT medical advice. Findings are constrained to retrieved PubMed abstracts "
            "(full-text PDFs are not routinely ingested), single-shot LLM extraction may miss drugs outside top-k chunks, "
            "and deterministic scores reflect heuristic literature weights rather than clinical efficacy or safety clearance."
        )

        self.brief = RepurposingBrief(
            disease=self.disease,
            date_run=date.today().isoformat(),
            method_summary=method_summary,
            candidates=candidate_drugs,
            limitations=limitations,
        )

        self.trace.append({
            "step": "synthesize",
            "brief_candidates": len(candidate_drugs),
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })

    # ----- validate guardrails + persist outputs/trace -----
    def _validate_and_save(self):
        """Parts 6.2 & 6.3 — enforce the citation guardrail, then persist the artifacts."""
        if self.brief is None:
            raise ValueError("Cannot validate and save: self.brief is None.")

        verified = 0
        rejected: List[str] = []
        for cand in self.brief.candidates:
            for cit in cand.citations:
                clean_p = str(cit.pmid).replace("PMID:", "").strip()
                if clean_p in self.allowed_pmids:
                    verified += 1
                else:
                    rejected.append(clean_p)

        self.trace.append({
            "step": "validate_citations",
            "verified_citations": verified,
            "rejected_citations": len(rejected),
            "rejected_pmids": rejected,
            "passed": len(rejected) == 0,
        })

        if rejected:
            raise ValueError(
                f"Citation guardrail violation: rejected out-of-cache PMIDs {rejected}"
            )

        out_dir = Path("outputs")
        run_dir = Path("runs")
        out_dir.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)

        safe_disease = _safe_filename(self.disease)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")

        json_path = out_dir / f"brief_{safe_disease}.json"
        md_path = out_dir / f"brief_{safe_disease}.md"
        trace_path = run_dir / f"trace_{ts}_{safe_disease}.jsonl"

        json_path.write_text(self.brief.model_dump_json(indent=2), encoding="utf-8")
        md_path.write_text(brief_to_markdown(self.brief), encoding="utf-8")
        with trace_path.open("w", encoding="utf-8") as tf:
            for rec in self.trace:
                tf.write(json.dumps(rec) + "\n")
