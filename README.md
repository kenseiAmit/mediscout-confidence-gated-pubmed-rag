<div align="center">
  <img src="assets/hero-banner.svg" alt="MediScout Banner" width="100%"/>
  <br/><br/>
  <a href="https://github.com/kenseiAmit/mediscout-confidence-gated-pubmed-rag/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/kenseiAmit/mediscout-confidence-gated-pubmed-rag/ci.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI" alt="CI"/></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-10B981?style=for-the-badge" alt="MIT"/></a>
  <a href="https://kenseiamit.github.io"><img src="https://img.shields.io/badge/Portfolio-kenseiamit.github.io-0EA5E9?style=for-the-badge" alt="Portfolio"/></a>
</div>

# MediScout — Confidence-Gated Agentic PubMed RAG

A **7-stage confidence-gated drug-repurposing research agent** over `ChromaDB` (`1,489` seeded PubMed abstracts) with logistic-regression calibrated fallback (`tau = 0.660`), live `NCBI E-utilities` ingestion, subset-invariant LLM reranking, single-substance entity gating, and strict `PMID` whitelist validation.

> [!NOTE]
> The pre-built `78.9 MB` ChromaDB vector index (`mediscout_pubmed_seed_chroma.tar.gz`) is attached to the **`v1.0.0` GitHub Release** to keep repository clones lightweight.

<p align="center">
  <img src="assets/live-demo.svg" alt="MediScout Live CLI Demo" width="100%"/>
</p>

## System Architecture

<p align="center">
  <img src="docs/images/architecture_blueprint.png" alt="MediScout Architecture Blueprint" width="100%"/>
</p>

## Empirical Calibration & Fallback Evidence

- **Logistic Threshold Calibration (`tau = 0.660`):** Cleanly separates `12` in-domain diseases (`mean = 0.6876`, `min = 0.6645`) from `9` out-of-domain rare diseases (`mean = 0.6261`, `max = 0.6550`).
- **Live Fallback (`Ehlers-Danlos syndrome`):** Initial confidence `0.6061 < 0.660` triggered live PubMed fetch of `25` articles (`+44` chunks -> `1,533` total), lifting re-query confidence to `0.7233` (`+0.1172`).

<p align="center">
  <img src="docs/images/tau_calibration_separation.png" alt="Tau Calibration Separation" width="49%"/>
  <img src="docs/images/repurposing_guardrail_funnel.png" alt="Corpus and Guardrail Funnel" width="49%"/>
</p>


### Additional Empirical Telemetry

![4-Indication Epistemic Confidence Gate & Evidence Yield](docs/images/cross_indication_evidence_matrix.png)

## Quick Start & Offline Verification

```bash
pip install -r requirements-ci.txt
PYTHONPATH=src pytest -q
```
