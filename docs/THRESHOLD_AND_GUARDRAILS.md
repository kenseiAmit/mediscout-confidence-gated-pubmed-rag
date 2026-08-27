# MediScout — Project Report

## 1. What the solution does

MediScout is a stateful, confidence-gated AI drug-repurposing research agent implemented in `project/starter/` (`agent.py`, `tools.py`, `extractor.py`, `scoring.py`, `reporting.py`). For a given target disease, the agent executes a seven-stage pipeline:

1. **Internal RAG Retrieval (`tool_retrieve_internal`)**: Embeds the disease query with `text-embedding-3-small` and retrieves the top-`k` (`k=12`) chunks from the local `pubmed_seed` ChromaDB collection (1,489 pre-seeded PubMed chunks).
2. **Confidence Evaluation (`tool_evaluate_retrieval`)**: Computes a scalar confidence in `[0, 1]` blending maximum cosine similarity (`0.50`), top-5 mean similarity (`0.25`), max-minus-mean margin (`0.15`), and a 5-year recency indicator (`0.10`).
3. **Confidence-Gated Live Fallback (`tool_fetch_live`)**: If `confidence < tau`, the agent queries live PubMed via `query_pubmed` (prioritizing repurposing/therapeutic literature), embeds and upserts the new records into ChromaDB (`PMID:<id>#c0` with primitive metadata), and re-queries + re-evaluates confidence.
4. **LLM Reranking (`llm_rerank_docs`)**: Reorders the retrieved top-`k` documents by drug-repurposing relevance while enforcing the strict subset invariant so no external PMIDs are introduced.
5. **Candidate Extraction & Filtering (`llm_extract_candidates`)**: Uses `chat_json` to extract structured `CandidateEvidence` objects and enforces single-substance / fixed-dose combination entity gating plus strict PMID whitelisting.
6. **Deterministic Scoring & Ranking (`score_from_features`)**: Computes a reproducible `[0, 1]` score from `config.yaml` weights (evidence tier, `model × outcome` quality including negative `harm` penalty, mechanism coverage, PMID volume, extractor confidence, and `+0.2` bonus for `phase-2`/`phase-3` human-benefit evidence) with deterministic tie-breaking.
7. **Brief Synthesis, Guardrail Validation & Audit Logging (`_build_brief`, `_validate_and_save`, `brief_to_markdown`)**: Generates grounded 1–2 line mechanism hypotheses and rationales, verifies every citation PMID against `self.allowed_pmids`, and writes `outputs/brief_<Disease>.json`, `outputs/brief_<Disease>.md`, and `runs/trace_<timestamp>_<Disease>.jsonl`.

## 2. Threshold ($\tau$) justification

To calibrate the confidence threshold $\tau$, I ran `estimate_tau()` in `retrieval_tools.py` across 12 in-domain diseases (e.g., Parkinson's disease, Glioblastoma, NASH, Alzheimer's disease) and 9 out-of-domain/rare diseases (e.g., Ehlers-Danlos syndrome, POEMS syndrome, Sickle Cell Disease, Cystic Fibrosis). Fitting a logistic regression classifier to the resulting retrieval confidence scores yielded the following separation:

```text
Tau = 0.660
Mean & Min in-domain conf:  0.6876089731107156  0.6645061883330344
Mean & Max out-domain confs: 0.6260578362809287  0.6550023525953292
```

I set `tau: 0.66` in `config.yaml`, which sits cleanly in the gap between the highest out-of-domain confidence (`0.6550`) and the lowest in-domain confidence (`0.6645`). Raising $\tau$ (higher sensitivity/recall for fallback) triggers live PubMed fetches more aggressively—increasing latency, API calls, and store growth on borderline queries—whereas lowering $\tau$ (higher precision for fallback) avoids unnecessary fetches but risks answering sparse or out-of-domain queries from weak internal abstracts. At `0.66`, well-covered diseases (`Parkinson's disease`: `0.676`, `NASH`: `0.693`, `Glioblastoma`: `0.686`) answer directly from internal RAG, while unrepresented diseases (`Ehlers-Danlos syndrome`: `0.606`) reliably trigger the live fallback.

## 3. How you dealt with hallucinations

Multiple layered guardrails prevent fabricated citations, non-actionable entities, and ungrounded claims:

- **Reranker Subset Invariant (`tools.py`)**: `llm_rerank_docs` validates returned IDs against the input `docs` dictionary and never introduces new documents.
- **PMID Whitelisting (`extractor.py`)**: `llm_extract_candidates` strips `"PMID:"` prefixes and filters both candidate-level `pmids` and `contexts[].pmid` against `allowed_pmids`, dropping any candidate left with zero valid PMIDs and recording `dropped_out_of_cache_pmids`.
- **Entity Gating (`extractor.py`)**: `_is_valid_drug_entity` combines `_looks_like_single_substance` with a class/intervention regex (`_CLASS_OR_NON_DRUG_RE`) and `entity_type in {"single_agent", "fixed_dose_combo"}` to reject broad classes (e.g., `"statins"`, `"SGLT2 inhibitors"`, `"Hypoglycemic Agents"`), delivery platforms (`"Liposomes"`), and devices/procedures.
- **Grounded Narratives (`agent.py`)**: `llm_write_candidate_narrative` prompts the LLM to summarize strictly from the retrieved `evidence_snippets` and validates against `Narrative`.
- **Final Validation Gate (`_validate_and_save`)**: Before writing any output files, the agent verifies every `citation.pmid` in `self.brief.candidates` against `self.allowed_pmids`, logs `validate_citations` (`verified_citations`, `rejected_citations`, `passed`) to the JSONL trace, and raises `ValueError` if any out-of-cache PMID is detected (verified via unit test `test_validate_and_save_rejects_hallucinated_pmid`).

## 4. Fallback evidence

The live-fetch fallback path fired cleanly on **Ehlers-Danlos syndrome** (`runs/trace_20261223_112248_Ehlers_Danlos_syndrome.jsonl`), where initial internal retrieval scored below $\tau = 0.66$:

- **`evaluate`**: `confidence = 0.6061 < tau = 0.66` (`below_tau: true`, `action: "live_fetch"`).
- **`live_fetch`**: Fetched and upserted `25` live PubMed articles (`articles_upserted: 25`), growing the persisted ChromaDB collection from `1,489` to `1,533` chunks (`+44` chunks).
- **`requery`**: Re-querying the augmented store raised confidence from `0.6061` to `0.7233` (`confidence_delta: +0.1172`), exceeding $\tau$ and surfacing fresh 2025–2026 PubMed records (`PMID:42242906`, `PMID:42484708`, etc.).
- **`extract`**: Entity gating also caught and rejected `1` non-drug entity (`raw_candidates: 1`, `rejected_entities: 1`) in the live abstracts.

## 5. Limitations

- **Research Tooling Only (Not Medical Advice)**: MediScout is an automated literature-scouting prototype and does not provide clinical recommendations, dosing, or safety clearance.
- **Abstract-Only Coverage & Gaps**: Default runs embed PubMed titles and abstracts (`full_text=False`); full-text PDFs via Unpaywall are optional/best-effort due to paywalls and variable PDF availability, so drug mentions confined to full-text tables/supplements are missed.
- **Single-Shot Extraction & Top-`k` Cutoff**: Extraction inspects the top `k=12` reranked chunks in a single LLM pass, which can miss valid candidates present in lower-ranked abstracts or multi-chunk splits.
- **Heuristic Scoring**: Deterministic scores reflect literature metadata and heuristic weights from `config.yaml` rather than clinical effect size, trial quality, or pharmacovigilance risk.
