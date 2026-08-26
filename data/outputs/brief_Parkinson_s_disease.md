# UdaciScan Drug-Repurposing Brief: Parkinson's disease

- **Date Run:** 2026-12-23
- **Method Summary:** Retrieved top-12 ChromaDB abstracts (confidence 0.676 >= tau=0.66), LLM-reranked, extracted single-substance candidates, and scored deterministically.

> **Disclaimer:** Research tooling only — **not medical advice**. All claims are strictly grounded in retrieved PubMed abstracts.

## Ranked Repurposing Candidates

| Rank | Candidate Drug | Evidence Level | Score | Supporting PMIDs |
| --- | --- | --- | --- | --- |
| 1 | **Metformin** | `preclinical` | 0.4900 | [40003982](https://pubmed.ncbi.nlm.nih.gov/40003982/), [39149559](https://pubmed.ncbi.nlm.nih.gov/39149559/) |

### 1. Metformin
- **Score:** 0.4900 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** Repurposing diabetes medications may target ferroptosis in Parkinson's disease.
- **Rationale:** Both Parkinson's disease and type 2 diabetes share common biochemical pathways that contribute to tissue damage.
- **Citations:**
  - **PMID:40003982** (2025) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/40003982/)) — *Targeting Ferroptosis in Parkinson's: Repurposing Diabetes Drugs as a Promising Treatment.*: ". Repurposing existing diabetes medications that have well-established safety profiles for Parkinson's disease treatment could significantly reduce the time and cost associated with drug development and could offer a more comprehensive approach to managing Parkinson's disease compared to treatmen..."
  - **PMID:39149559** (2024) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/39149559/)) — *Antidiabetic drugs in Parkinson's disease.*: "This review explores the intricate connections between type 2 diabetes (T2D) and Parkinson's disease (PD), both prevalent chronic conditions that primarily affect the aging population. These diseases share common early biochemical pathways that contribute to tissue damage. This manuscript also sy..."

## Limitations & Scope

Research tooling only — NOT medical advice. Findings are constrained to retrieved PubMed abstracts (full-text PDFs are not routinely ingested), single-shot LLM extraction may miss drugs outside top-k chunks, and deterministic scores reflect heuristic literature weights rather than clinical efficacy or safety clearance.
