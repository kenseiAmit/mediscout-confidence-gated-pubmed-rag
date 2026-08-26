# UdaciScan Drug-Repurposing Brief: Glioblastoma

- **Date Run:** 2026-12-23
- **Method Summary:** Retrieved top-12 ChromaDB abstracts (confidence 0.686 >= tau=0.66), LLM-reranked, extracted single-substance candidates, and scored deterministically.

> **Disclaimer:** Research tooling only — **not medical advice**. All claims are strictly grounded in retrieved PubMed abstracts.

## Ranked Repurposing Candidates

| Rank | Candidate Drug | Evidence Level | Score | Supporting PMIDs |
| --- | --- | --- | --- | --- |
| 1 | **Metformin** | `phase-2` | 0.7775 | [38891882](https://pubmed.ncbi.nlm.nih.gov/38891882/), [38914751](https://pubmed.ncbi.nlm.nih.gov/38914751/) |
| 2 | **Temozolomide** | `phase-3` | 0.5650 | [40544306](https://pubmed.ncbi.nlm.nih.gov/40544306/), [36195821](https://pubmed.ncbi.nlm.nih.gov/36195821/), [39327380](https://pubmed.ncbi.nlm.nih.gov/39327380/) |
| 3 | **Aspirin** | `phase-2` | 0.4550 | [40544306](https://pubmed.ncbi.nlm.nih.gov/40544306/) |
| 4 | **Disulfiram** | `phase-2` | 0.4550 | [40544306](https://pubmed.ncbi.nlm.nih.gov/40544306/) |
| 5 | **Stiripentol** | `preclinical` | 0.2550 | [36195821](https://pubmed.ncbi.nlm.nih.gov/36195821/) |
| 6 | **Trihexyphenidyl** | `preclinical` | 0.2200 | [39386028](https://pubmed.ncbi.nlm.nih.gov/39386028/) |

### 1. Metformin
- **Score:** 0.7775 | **Evidence Level:** `phase-2`
- **Mechanism Hypothesis:** Metformin may act as an anti-angiogenic supplemental treatment for glioblastoma.
- **Rationale:** Glioblastoma is aggressive and has a high recurrence rate despite current therapies, indicating a need for additional treatment options.
- **Citations:**
  - **PMID:38891882** (2024) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/38891882/)) — *Advances in Anti-Cancer Drug Development: Metformin as Anti-Angiogenic Supplemental Treatment for Glioblastoma.*: "According to the WHO 2016 classification, glioblastoma is the most prevalent primary tumor in the adult central nervous system (CNS) and is categorized as grade IV. With an average lifespan of about 15 months from diagnosis, glioblastoma has a poor prognosis and presents a significant treatment c..."
  - **PMID:38914751** (2024) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/38914751/)) — *Role of renin angiotensin system inhibitors and metformin in Glioblastoma Therapy: a review.*: "Glioblastoma multiforme (GBM) is a highly aggressive and incurable disease accounting for about 10,000 deaths in the USA each year. Despite the current treatment approach which includes surgery with chemotherapy and radiation therapy, there remains a high prevalence of recurrence. Notable improve..."

### 2. Temozolomide
- **Score:** 0.5650 | **Evidence Level:** `phase-3`
- **Mechanism Hypothesis:** Temozolomide is used as a chemotherapy treatment for glioblastoma multiforme.
- **Rationale:** Current treatment strategies for glioblastoma include surgery, radiation, and chemotherapy, but survival rates remain low.
- **Citations:**
  - **PMID:40544306** (2025) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/40544306/)) — *A novel approach to enhance glioblastoma multiforme treatment efficacy: non-coding RNA targeted therapy and adjuvant approaches.*: "Glioblastoma multiforme (GBM) is a lethal brain tumor. With the current gold standard chemotherapy treatment, temozolomide (TMZ), many patients do not survive beyond one year. While the urgency of researching novel treatments is understandable, the prohibitively high costs and the prolonged durat..."
  - **PMID:36195821** (2022) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/36195821/)) — *Repurposing an Antiepileptic Drug for the Treatment of Glioblastoma.*: "Glioblastoma multiforme (GBM) is a grade IV, highly proliferative, and malignant form of brain tumor with a 5-year survival rate at ~ 5%. Current treatment strategies for GBM include surgery, radiation, and chemotherapy. Major challenges in GBM management include difficulties in surgical resectio..."
  - **PMID:39327380** (2024) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/39327380/)) — *Recent Advances in Marine-Derived Nanoformulation for the Management of Glioblastoma.*: "Glioma is the most common and aggressive type of central nervous system tumor as categorized by the World Health Organization. Glioblastoma (GBA), in general, exhibits a grim prognosis and short life expectancy, rarely exceeding 14 months. The dismal prognosis is primarily attributed to the devel..."

### 3. Aspirin
- **Score:** 0.4550 | **Evidence Level:** `phase-2`
- **Mechanism Hypothesis:** Aspirin may enhance the efficacy of glioblastoma treatment through non-coding RNA targeted therapy.
- **Rationale:** Current treatments like temozolomide have limited survival rates, highlighting the need for novel, cost-effective approaches.
- **Citations:**
  - **PMID:40544306** (2025) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/40544306/)) — *A novel approach to enhance glioblastoma multiforme treatment efficacy: non-coding RNA targeted therapy and adjuvant approaches.*: "Glioblastoma multiforme (GBM) is a lethal brain tumor. With the current gold standard chemotherapy treatment, temozolomide (TMZ), many patients do not survive beyond one year. While the urgency of researching novel treatments is understandable, the prohibitively high costs and the prolonged durat..."

### 4. Disulfiram
- **Score:** 0.4550 | **Evidence Level:** `phase-2`
- **Mechanism Hypothesis:** Disulfiram may enhance the efficacy of glioblastoma treatment through non-coding RNA targeted therapy.
- **Rationale:** Current treatments like temozolomide have limited survival rates, indicating a need for novel, cost-effective therapies.
- **Citations:**
  - **PMID:40544306** (2025) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/40544306/)) — *A novel approach to enhance glioblastoma multiforme treatment efficacy: non-coding RNA targeted therapy and adjuvant approaches.*: "Glioblastoma multiforme (GBM) is a lethal brain tumor. With the current gold standard chemotherapy treatment, temozolomide (TMZ), many patients do not survive beyond one year. While the urgency of researching novel treatments is understandable, the prohibitively high costs and the prolonged durat..."

### 5. Stiripentol
- **Score:** 0.2550 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** Stiripentol may target pathways involved in the proliferation of glioblastoma cells.
- **Rationale:** The evidence suggests potential repurposing of an antiepileptic drug for treating a highly malignant brain tumor.
- **Citations:**
  - **PMID:36195821** (2022) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/36195821/)) — *Repurposing an Antiepileptic Drug for the Treatment of Glioblastoma.*: "Glioblastoma multiforme (GBM) is a grade IV, highly proliferative, and malignant form of brain tumor with a 5-year survival rate at ~ 5%. Current treatment strategies for GBM include surgery, radiation, and chemotherapy. Major challenges in GBM management include difficulties in surgical resectio..."

### 6. Trihexyphenidyl
- **Score:** 0.2200 | **Evidence Level:** `preclinical`
- **Mechanism Hypothesis:** Trihexyphenidyl targets muscarinic receptors, potentially influencing glioblastoma growth.
- **Rationale:** The drug alters the growth of mesenchymal glioblastoma in vivo, which is known for its aggressive behavior and therapy resistance.
- **Citations:**
  - **PMID:39386028** (2024) ([PubMed](https://pubmed.ncbi.nlm.nih.gov/39386028/)) — *Muscarinic receptor drug trihexyphenidyl can alter growth of mesenchymal glioblastoma <i>in vivo</i>.*: "Glioblastoma (GBM) is the most commonly occurring and most aggressive primary brain tumor. Transcriptomics-based tumor subtype classification has established the mesenchymal lineage of GBM (MES-GBM) as cancers with particular aggressive behavior and high levels of therapy resistance. Previously i..."

## Limitations & Scope

Research tooling only — NOT medical advice. Findings are constrained to retrieved PubMed abstracts (full-text PDFs are not routinely ingested), single-shot LLM extraction may miss drugs outside top-k chunks, and deterministic scores reflect heuristic literature weights rather than clinical efficacy or safety clearance.
