# UdaciScan Drug-Repurposing Brief: NASH

- **Date Run:** 2026-12-23
- **Method Summary:** Retrieved top-12 ChromaDB abstracts (confidence 0.693 >= tau=0.66), LLM-reranked, extracted single-substance candidates, and scored deterministically.

> **Disclaimer:** Research tooling only — **not medical advice**. All claims are strictly grounded in retrieved PubMed abstracts.

## Ranked Repurposing Candidates

| Rank | Candidate Drug | Evidence Level | Score | Supporting PMIDs |
| --- | --- | --- | --- | --- |
| 1 | **Niclosamide** | `preclinical` | 0.4833 | [31035006](https://pubmed.ncbi.nlm.nih.gov/31035006/) |
| 2 | **Disulfiram** | `preclinical` | 0.4783 | [36369291](https://pubmed.ncbi.nlm.nih.gov/36369291/) |
| 3 | **Denosumab** | `preclinical` | 0.4067 | [33208241](https://pubmed.ncbi.nlm.nih.gov/33208241/) |
| 4 | **KRX-104130** | `preclinical` | 0.4017 | [35409167](https://pubmed.ncbi.nlm.nih.gov/35409167/) |

### 1. Niclosamide
- **Score:** 0.4833 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** Niclosamide ethanolamine (NEN) is repositioned to address lipotoxicity in NASH.
- **Rationale:** NASH is linked to metabolic disorders, and there are currently no effective treatments available.
- **Citations:**
  - **PMID:31035006** (2019) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/31035006/)) — *Repositioning of niclosamide ethanolamine (NEN), an anthelmintic drug, for the treatment of lipotoxicity.*: "Nonalcoholic steatohepatitis (NASH) is a common liver disease associated with metabolic disorders, including obesity and type 2 diabetes (T2D). Despite its worldwide prevalence, there are no effective drugs for the treatment of NASH. The progression of NASH is mainly accelerated by reactive oxyge..."

### 2. Disulfiram
- **Score:** 0.4783 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** Disulfiram modulates the gut microbiota and bile acid metabolism in relation to NASH.
- **Rationale:** In a mouse model, disulfiram ameliorates NASH in a gut microbiota-dependent manner.
- **Citations:**
  - **PMID:36369291** (2022) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/36369291/)) — *Disulfiram ameliorates nonalcoholic steatohepatitis by modulating the gut microbiota and bile acid metabolism.*: "Nonalcoholic steatohepatitis (NASH) has been linked with the gut-liver axis. Here, we investigate the potential for repurposing disulfiram (DSF), a drug commonly used to treat chronic alcoholism, for NASH. Using a mouse model, we show that DSF ameliorates NASH in a gut microbiota-dependent manner..."

### 3. Denosumab
- **Score:** 0.4067 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** Denosumab is a human monoclonal antibody that binds and inhibits specific pathways related to nonalcoholic fatty liver disease.
- **Rationale:** NASH is an advanced phenotype of NAFLD, which currently lacks approved treatments, highlighting the need for drug repurposing.
- **Citations:**
  - **PMID:33208241** (2020) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/33208241/)) — *Treatment of nonalcoholic fatty liver disease with an anti-osteoporotic medication: A hypothesis on drug repurposing.*: "Nonalcoholic fatty liver disease (NAFLD) is a disease of high prevalence without any approved treatment. Nonalcoholic steatohepatitis (NASH) is an advanced phenotype of the disease and the main focus of ongoing clinical trials. Denosumab, a human monoclonal antibody, which binds and inhibits the..."

### 4. KRX-104130
- **Score:** 0.4017 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** KRX-104130 acts as an MCHR1 antagonist, potentially influencing pathways related to hepatic lipid metabolism.
- **Rationale:** Administration of KRX-104130 reduced hepatic lipid accumulation and liver injury in a model, suggesting its therapeutic potential for NASH.
- **Citations:**
  - **PMID:35409167** (2022) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/35409167/)) — *Identification and New Indication of Melanin-Concentrating Hormone Receptor 1 (MCHR1) Antagonist Derived from Machine Learning and Transcriptome-Based Drug Repositioning Approaches.*: "administration of KRX-104130 showed a protective effect by reducing hepatic lipid accumulation, liver injury, and histopathological changes, indicating a promising prospect for the therapeutic effect of NASH as a new indication for MCHR1 antagonists."

## Limitations & Scope

Research tooling only — NOT medical advice. Findings are constrained to retrieved PubMed abstracts (full-text PDFs are not routinely ingested), single-shot LLM extraction may miss drugs outside top-k chunks, and deterministic scores reflect heuristic literature weights rather than clinical efficacy or safety clearance.
