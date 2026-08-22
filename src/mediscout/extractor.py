"""
Part 4 — Candidate extraction (LLM information extraction).

You implement `llm_extract_candidates`. It asks an LLM to read the reranked docs
and return structured drug candidates, then you VALIDATE and FILTER the result.

Two helpers are provided for you:
  * `_looks_like_single_substance` — rejects obvious drug *classes* / delivery
    systems / devices via a keyword blocklist.
  * `_payload` — builds the compact JSON payload (with a response schema example)
    to hand the LLM.

Hard rules you must enforce (Part 4.2):
  * Keep only single substances or fixed-dose combos (reject classes/devices/platforms).
  * Every PMID on a candidate MUST be in `allowed_pmids` (the retrieved cache) —
    this is the main defense against hallucinated citations.
  * The result must validate against the `CandidateEvidence` Pydantic model.
"""
import re
from typing import List, Dict, Any
from .llm_utils import chat_json
from .schema import CandidateEvidence, EvidenceContext

# Cheap blockers for classes/platforms. This prevents the LLM from returning overly
# broad drug classes (e.g. "Hypoglycemic Agents") or delivery tech (e.g. "Nanoparticles")
# instead of specific, repurposable substances.
_BAD_TOKEN_RE = re.compile(
    r"\b("
    r"agents?|class|classes|therapy|therapies|treatment|treatments|regimen|strategy|strategies|approach|approaches|"
    r"nanocarrier|nanocarriers|nanoparticle|nanoparticles|liposome|liposomes|micelle|micelles|hydrogel|hydrogels|"
    r"scaffold|scaffolds|vector|vectors|delivery|platform|formulation|formulations|device|devices"
    r")\b",
    re.I,
)

# Additional class/non-pharmacological blockers (e.g., "statins", "SGLT2 inhibitors", "PPAR-gamma agonists")
_CLASS_OR_NON_DRUG_RE = re.compile(
    r"\b("
    r"statins|incretins|fibrates|thiazolidinediones|sulfonylureas|biguanides|"
    r"agonists?|antagonists?|inhibitors?|blockers?|modulators?|activators?|analogues?|analogs?|"
    r"antibiotics?|antivirals?|antidepressants?|antipsychotics?|anticoagulants?|"
    r"corticosteroids?|steroids?|nsaids?|biologics?|monoclonal antibodies|"
    r"vaccines?|stem cells?|gene therapy|immunotherapy|chemotherapy|"
    r"exercise|diet|lifestyle|surgery|surgical|transplantation|acupuncture|placebo"
    r")\b",
    re.I,
)

_ALLOWED_ENTITY_TYPES = {"single_agent", "fixed_dose_combo"}


def _looks_like_single_substance(name: str) -> bool:
    """GIVEN: True if `name` looks like a single active substance or fixed-dose combo."""
    n = name.strip()
    if not n or len(n) < 3:
        return False
    # block obvious plurals / generic classes / platform words
    if _BAD_TOKEN_RE.search(n):
        return False
    # allow fixed-dose combos like "Lopinavir/Ritonavir"
    if "/" in n and len(n.split("/")) <= 3:
        return True
    # heuristic: avoid capitalized plurals ending in 'agents'
    if n.lower().endswith(" agents"):
        return False
    return True


def _is_valid_drug_entity(name: str, entity_type: str) -> bool:
    """Defense-in-depth entity gate: single substances or fixed-dose combos only."""
    if entity_type not in _ALLOWED_ENTITY_TYPES:
        return False
    if not _looks_like_single_substance(name):
        return False
    if _CLASS_OR_NON_DRUG_RE.search(name):
        return False
    return True


def _clean_pmid(pmid: Any) -> str:
    return str(pmid or "").strip().replace("PMID:", "")


def _payload(disease: str, docs: List[Dict[str, Any]], limit_docs: int = 12) -> str:
    """GIVEN: build the compact content payload (with a schema example) for the LLM."""
    items = []
    for d in docs[: min(limit_docs, len(docs))]:
        items.append({
            "id": d.get("id"),
            "pmid": (d.get("metadata") or {}).get("pmid"),
            "year": int((d.get("metadata") or {}).get("year") or 0),
            "mesh": (d.get("metadata") or {}).get("mesh") or [],
            "snippet": (d.get("text") or "").replace("\n", " ")[:800],
        })
    return str({
        "task": "Extract drug candidates and evidence features for repurposing.",
        "disease": disease,
        "docs": items,
        "response_schema": [{
            "drug_name": "Metformin",
            "normalized_name": "Metformin",   # INN/USAN if possible
            "pmids": ["12345678", "34567890"],
            "contexts": [{"pmid": "12345678", "model": "human", "outcome": "benefit"}],
            "mechanism_terms": ["AMPK", "mitochondria"],
            "evidence_tier": "phase-2",
            "entity_type": "single_agent",
            "confidence": 0.8,
        }],
    })


# Observable stats from the most recent extraction call (useful for trace/audit)
last_extraction_stats: Dict[str, int] = {
    "raw_candidates": 0,
    "rejected_entities": 0,
    "dropped_out_of_cache_pmids": 0,
    "rejected_no_valid_pmid": 0,
    "validated_candidates": 0,
}


def llm_extract_candidates(
    disease: str,
    docs: List[Dict[str, Any]],
    allowed_pmids: set[str],
) -> List[CandidateEvidence]:
    """Part 4 — Extract candidate drugs from the docs, then validate the LLM's output.

    Enforces Part 4.2 validation rules:
      * keep only single substances / fixed-dose combos; reject drug classes, delivery
        systems, and devices/procedures;
      * every PMID (on the candidate and on each of its contexts) must be present in
        `allowed_pmids`;
      * each survivor must validate against `CandidateEvidence` / `EvidenceContext` and
        remain backed by at least one allowed PMID.
    """
    global last_extraction_stats
    last_extraction_stats = {
        "raw_candidates": 0,
        "rejected_entities": 0,
        "dropped_out_of_cache_pmids": 0,
        "rejected_no_valid_pmid": 0,
        "validated_candidates": 0,
    }

    if not docs or not allowed_pmids:
        return []

    clean_allowed = {_clean_pmid(p) for p in allowed_pmids if _clean_pmid(p)}

    system = (
        "You are a biomedical information extraction specialist for drug repurposing. "
        "Extract ONLY specific single-agent drugs or fixed-dose combinations (e.g., 'Metformin', "
        "'Lopinavir/Ritonavir') explicitly mentioned in the provided documents as candidates for "
        "the target disease. Do NOT extract broad drug classes (e.g., 'statins', 'SGLT2 inhibitors', "
        "'hypoglycemic agents'), delivery platforms ('nanoparticles', 'liposomes'), or devices/procedures. "
        "Use ONLY PMIDs present in the input documents; never invent PMIDs or data. "
        "Return a JSON object {\"candidates\": [<object>, ...]} where EACH element is a full JSON object "
        "(NOT a plain string) with keys: drug_name, normalized_name, pmids, contexts "
        "(list of {\"pmid\": ..., \"model\": \"human|animal|in_vitro\", \"outcome\": \"benefit|no_effect|harm|mixed\"}), "
        "mechanism_terms, evidence_tier (\"preclinical|phase-1|phase-2|phase-3\"), "
        "entity_type (\"single_agent|fixed_dose_combo|...\"), and confidence (0.0 to 1.0)."
    )
    user = _payload(disease, docs, limit_docs=len(docs))

    raw = chat_json(system, user, temperature=0.1, max_retries=1)
    if isinstance(raw, list):
        raw_list = raw
    elif isinstance(raw, dict):
        raw_list = raw.get("candidates") or raw.get("drugs") or raw.get("results") or []
    else:
        raw_list = []

    if not isinstance(raw_list, list):
        return []

    last_extraction_stats["raw_candidates"] = len(raw_list)
    tier_rank = {"preclinical": 0, "phase-1": 1, "phase-2": 2, "phase-3": 3}
    merged: Dict[str, CandidateEvidence] = {}

    for item in raw_list:
        if not isinstance(item, dict):
            continue

        drug_name = str(item.get("drug_name") or "").strip()
        norm_name = str(item.get("normalized_name") or drug_name).strip()
        entity_type = str(item.get("entity_type") or "other").strip()

        if not _is_valid_drug_entity(norm_name, entity_type) or not _is_valid_drug_entity(drug_name, entity_type):
            last_extraction_stats["rejected_entities"] += 1
            continue

        # Filter candidate-level PMIDs against allowed_pmids
        raw_pmids = [_clean_pmid(p) for p in (item.get("pmids") or []) if _clean_pmid(p)]
        valid_pmids = []
        for p in raw_pmids:
            if p in clean_allowed:
                if p not in valid_pmids:
                    valid_pmids.append(p)
            else:
                last_extraction_stats["dropped_out_of_cache_pmids"] += 1

        # Filter contexts against allowed_pmids and validate EvidenceContext
        valid_contexts: List[EvidenceContext] = []
        for ctx in (item.get("contexts") or []):
            if not isinstance(ctx, dict):
                continue
            cp = _clean_pmid(ctx.get("pmid"))
            if cp not in clean_allowed:
                if cp:
                    last_extraction_stats["dropped_out_of_cache_pmids"] += 1
                continue
            try:
                ev_ctx = EvidenceContext(
                    pmid=cp,
                    model=ctx.get("model", "in_vitro"),
                    outcome=ctx.get("outcome", "mixed"),
                )
                valid_contexts.append(ev_ctx)
                if cp not in valid_pmids:
                    valid_pmids.append(cp)
            except Exception:
                continue

        if not valid_pmids:
            last_extraction_stats["rejected_no_valid_pmid"] += 1
            continue

        tier = item.get("evidence_tier", "preclinical")
        if tier not in tier_rank:
            tier = "preclinical"

        try:
            conf = float(item.get("confidence", 0.5))
        except Exception:
            conf = 0.5
        conf = max(0.0, min(1.0, conf))

        mech_terms = [str(t).strip() for t in (item.get("mechanism_terms") or []) if str(t).strip()]

        try:
            cand = CandidateEvidence(
                drug_name=drug_name or norm_name,
                normalized_name=norm_name,
                pmids=valid_pmids,
                contexts=valid_contexts,
                mechanism_terms=mech_terms,
                evidence_tier=tier,
                entity_type=entity_type,  # type: ignore[arg-type]
                confidence=conf,
            )
        except Exception:
            continue

        key = cand.normalized_name.lower()
        if key not in merged:
            merged[key] = cand
        else:
            prev = merged[key]
            combined_pmids = list(dict.fromkeys(prev.pmids + cand.pmids))
            combined_ctx = prev.contexts + cand.contexts
            combined_mech = list(dict.fromkeys(prev.mechanism_terms + cand.mechanism_terms))
            best_tier = prev.evidence_tier if tier_rank[prev.evidence_tier] >= tier_rank[cand.evidence_tier] else cand.evidence_tier
            merged[key] = CandidateEvidence(
                drug_name=prev.drug_name,
                normalized_name=prev.normalized_name,
                pmids=combined_pmids,
                contexts=combined_ctx,
                mechanism_terms=combined_mech,
                evidence_tier=best_tier,
                entity_type=prev.entity_type,
                confidence=max(prev.confidence, cand.confidence),
            )

    validated = list(merged.values())
    last_extraction_stats["validated_candidates"] = len(validated)
    return validated
