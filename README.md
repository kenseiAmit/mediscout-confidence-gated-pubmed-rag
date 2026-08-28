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
