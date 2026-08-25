"""
Minimal shared life‑sciences action space for agentic LLMs

This module provides a robust, production-grade set of tools for life sciences
research, designed for reliable use by LLM-based agents. It features a
domain-aware rate limiter, structured JSON outputs, and resilient error handling.

It exposes a compact set of tools covering:
- Literature retrieval (PubMed, arXiv, Scholar)
- Evidence extraction (PDF + web)
- Clinical/genetics reasoning (ClinVar, OMIM)
- Sequence analytics (NCBI BLAST)
- Clinical trial interrogation (ClinicalTrials.gov)
- Local pharmacovigilance + knowledge bases (FAERS CSVs, OMIM.csv, ClinVar TSV)
- A persistent REPL for quick data work (with optional Bash/R shebangs)

Nine core callables used by agents:
    query_pubmed, query_scholar, query_arxiv,
    extract_pdf_content, extract_url_content,
    query_clinvar, query_omim,
    blast_sequence,
    run_python_repl
Plus: query_clinicaltrials (live endpoint) and 3 local-KB helpers:
    query_local_clinvar, query_local_omim, query_local_faers

Dependencies (install what you need):
    pip install requests pandas beautifulsoup4 lxml biopython pypdf2 arxiv
Optional (improve extraction):
    pip install readability-lxml feedparser

Environment variables:
    ENTREZ_EMAIL          -> your.email@example.com  (required by NCBI E-utilities)
    NCBI_API_KEY          -> optional E-utilities key (higher rate limits)
    OMIM_API_KEY          -> required for live OMIM API
    ACTIONSPACE_USER_AGENT-> optional, sent to remote services where allowed

Local data (paths can be overridden per-call):
    ./data/clinvar_snapshot.tsv
    ./data/omim_catalog.csv
    ./data/faers/faers_*.csv

Note:
- Google Scholar scraping is inherently brittle; it’s included as a best‑effort backup.
"""
from __future__ import annotations

import os
import re
import sys
import glob
import json
import time
import math
import shutil
import logging
from io import BytesIO, StringIO
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd
import requests
from dotenv import load_dotenv

# --- Environment variables  -------------------------------------------------

from dotenv import load_dotenv
load_dotenv(dotenv_path="entrez.env")

# --- Per-domain rate limiter (polite API usage) -----------------------------
from urllib.parse import urlparse

class RateLimiter:
    def __init__(self, intervals: Dict[str, float]):
        self.intervals = intervals
        self.last: Dict[str, float] = {}

    def wait(self, key: str) -> None:
        interval = self.intervals.get(key, self.intervals.get("generic", 0.0))
        if interval <= 0:
            return
        now = time.monotonic()
        prev = self.last.get(key)
        if prev is not None:
            sleep_for = interval - (now - prev)
            if sleep_for > 0:
                time.sleep(sleep_for)
        self.last[key] = time.monotonic()

# NCBI: 3 req/s without key (~0.34s), ~10 req/s with key (~0.1s)
_ncbi_interval = 0.1 if os.getenv("NCBI_API_KEY") else 0.34
_limiter = RateLimiter({
    "ncbi": _ncbi_interval,
    "omim": 0.25,     # ~4 req/s
    "ctgov": 0.20,    # ~5 req/s
    "scholar": 5.0,   # be extra gentle
    "arxiv": 0.30,    # ~3 req/s
    "generic": 0.20,  # safe default for others
})

# Optional libraries (import lazily and guard usage)
try:
    from Bio import Entrez
    from Bio.Blast import NCBIWWW, NCBIXML
except Exception:  # pragma: no cover
    Entrez = None  # type: ignore
    NCBIWWW = None  # type: ignore
    NCBIXML = None  # type: ignore

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None  # type: ignore

try:
    import PyPDF2
except Exception:  # pragma: no cover
    PyPDF2 = None  # type: ignore

try:
    import arxiv as arxiv_py
except Exception:  # pragma: no cover
    arxiv_py = None  # type: ignore

try:  # optional, nicer web extraction
    from readability import Document as ReadabilityDoc  # type: ignore
except Exception:  # pragma: no cover
    ReadabilityDoc = None  # type: ignore

# ---------------------------------------------------------------------------
# Configuration & HTTP utilities
# ---------------------------------------------------------------------------
USER_AGENT = os.getenv(
    "ACTIONSPACE_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36",
)

NCBI_EMAIL = os.getenv("ENTREZ_EMAIL")
NCBI_API_KEY = os.getenv("NCBI_API_KEY")

if Entrez is not None:
    if not NCBI_EMAIL:
        logging.warning(
            "ENTREZ_EMAIL not set. Please export ENTREZ_EMAIL to comply with NCBI policy."
        )
    Entrez.email = NCBI_EMAIL or "anonymous@example.com"
    if NCBI_API_KEY:
        Entrez.api_key = NCBI_API_KEY

DEFAULT_TIMEOUT = 30

_session = requests.Session()
_adapter = requests.adapters.HTTPAdapter(max_retries=3)
_session.mount("http://", _adapter)
_session.mount("https://", _adapter)
_default_headers = {"User-Agent": USER_AGENT}


def _http_get(
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
    stream: bool = False,
) -> requests.Response:
    """HTTP GET with retries, timeouts, UA, and polite rate-limiting per domain."""
    def _rate_key_for_url(u: str) -> str:
        host = urlparse(u).netloc.lower()
        if host.endswith("ncbi.nlm.nih.gov"):
            return "ncbi"
        if host == "api.omim.org":
            return "omim"
        if host.endswith("clinicaltrials.gov"):
            return "ctgov"
        if host == "scholar.google.com":
            return "scholar"
        if host.endswith("arxiv.org"):
            return "arxiv"
        return "generic"

    _limiter.wait(_rate_key_for_url(url))
    h = dict(_default_headers)
    if headers:
        h.update(headers)
    resp = _session.get(url, params=params, headers=h, timeout=timeout, stream=stream)
    resp.raise_for_status()
    return resp



def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()

def _entrez_call(method: str, /, **kwargs):
    """Rate-limited wrapper around Bio.Entrez calls."""
    if Entrez is None:
        raise ImportError("biopython is required for NCBI E-utilities")
    _limiter.wait("ncbi")
    fn = getattr(Entrez, method)
    return fn(**kwargs)

# ---------------------------------------------------------------------------
# 1) Literature retrieval
# ---------------------------------------------------------------------------

def query_pubmed(
    query: str,
    max_results: int = 20,
    include_mesh: bool = True,
    include_citations: bool = False,
) -> List[Dict[str, Any]]:
    """Search PubMed and return rich metadata.

    Returns a list of dicts with keys: pmid, title, abstract, journal, year,
    authors, doi, pmcid, mesh_terms (optional), citations (optional: counts + ids).
    """
    if Entrez is None:
        raise ImportError("biopython is required: pip install biopython")

    # ESearch: get IDs
    handle = _entrez_call("esearch", db="pubmed", term=query, retmax=max_results)
    search = Entrez.read(handle)
    handle.close()
    id_list = search.get("IdList", [])
    if not id_list:
        return []

    # EFetch XML for rich fields
    handle = _entrez_call("efetch", db="pubmed", id=",".join(id_list), retmode="xml")
    records = Entrez.read(handle)
    handle.close()

    def _extract_year(article_dict: Dict[str, Any]) -> Optional[int]:
        """Robust year extraction across common PubMed XML layouts."""
        med = article_dict.get("MedlineCitation", {}) or {}
        art = med.get("Article", {}) or {}

        # 1) ArticleDate (often for online-first)
        try:
            ad = art.get("ArticleDate")
            if isinstance(ad, list) and ad:
                y = ad[0].get("Year")
                if y:
                    return int(y)
        except Exception:
            pass

        # 2) Journal PubDate Year
        try:
            ji = (art.get("Journal") or {}).get("JournalIssue") or {}
            pd = ji.get("PubDate") or {}
            y = pd.get("Year")
            if y:
                return int(y)
            # 2b) MedlineDate like "2003 Jan-Feb" or "1998 Spring"
            md = pd.get("MedlineDate")
            if md:
                m = re.search(r"(\d{4})", str(md))
                if m:
                    return int(m.group(1))
        except Exception:
            pass

        # 3) MedlineCitation Date* fallbacks
        for key in ("DateCompleted", "DateRevised", "DateCreated"):
            try:
                y = (med.get(key) or {}).get("Year")
                if y:
                    return int(y)
            except Exception:
                continue

        # 4) PubmedData History (PubStatus timestamps)
        try:
            hist = (article_dict.get("PubmedData") or {}).get("History") or []
            # Prefer 'pubmed'/'entrez'/'medline' statuses if available
            preferred_order = ("pubmed", "entrez", "medline", "received", "accepted", "revised", "aheadofprint")
            # Build a map of status->year
            status_years = {}
            for d in hist:
                status = str(d.get("PubStatus", "")).lower()
                y = d.get("Year")
                if y:
                    status_years[status] = int(y)
            for s in preferred_order:
                if s in status_years:
                    return status_years[s]
            # Otherwise return any year present
            if status_years:
                return sorted(status_years.values())[0]
        except Exception:
            pass

        return None

    articles: List[Dict[str, Any]] = []
    for article in records.get("PubmedArticle", []):
        med = article.get("MedlineCitation", {})
        art = med.get("Article", {})

        pmid = str(med.get("PMID", ""))
        title = art.get("ArticleTitle", "")
        abstract = " ".join(
            [p for p in (art.get("Abstract", {}) or {}).get("AbstractText", [])]
        )
        journal = ((art.get("Journal", {}) or {}).get("Title") or "")

        year = _extract_year(article)

        # Authors
        authors = []
        for au in (art.get("AuthorList") or []):
            last = au.get("LastName") or ""
            fore = au.get("ForeName") or ""
            collective = au.get("CollectiveName")
            name = collective or (f"{fore} {last}".strip())
            if name:
                authors.append(name)

        # Identifiers
        doi = None
        pmcid = None
        for iden in (art.get("ELocationID") or []):
            if getattr(iden, "attributes", {}).get("EIdType", "").lower() == "doi":
                doi = str(iden)
        for iden in (med.get("ArticleIdList") or []):
            if getattr(iden, "attributes", {}).get("IdType") == "doi":
                doi = str(iden)
            if getattr(iden, "attributes", {}).get("IdType") == "pmc":
                pmcid = str(iden)

        rec: Dict[str, Any] = {
            "pmid": pmid,
            "title": _clean_whitespace(str(title)),
            "abstract": _clean_whitespace(str(abstract)),
            "journal": _clean_whitespace(str(journal)),
            "year": year,
            "authors": authors,
            "doi": doi,
            "pmcid": pmcid,
        }

        if include_mesh:
            mesh_terms = []
            for mh in (med.get("MeshHeadingList") or []):
                desc = (mh.get("DescriptorName") or "")
                if desc:
                    mesh_terms.append(str(desc))
            rec["mesh_terms"] = mesh_terms

        articles.append(rec)

    if include_citations and id_list:
        # One ELink call to fetch "cited in" (who cites this paper)
        try:
            link = _entrez_call(
                "elink",
                dbfrom="pubmed",
                id=",".join(id_list),
                linkname="pubmed_pubmed_citedin",
            )
            link_rec = Entrez.read(link)
            link.close()
            cited_map: Dict[str, List[str]] = {}
            for item in link_rec:
                src = None
                if item.get("IdList"):
                    # First Id in IdList is the source
                    src_ids = [str(x) for x in item.get("IdList") if str(x).isdigit()]
                    src = src_ids[0] if src_ids else None
                tgt = []
                for ldb in item.get("LinkSetDb", []):
                    if ldb.get("Link"):
                        tgt.extend([str(x["Id"]) for x in ldb["Link"] if x.get("Id")])
                if src:
                    cited_map[src] = tgt
            for rec in articles:
                pmid = rec["pmid"]
                ids = cited_map.get(pmid, [])
                rec["citations"] = {"count": len(ids), "pmids": ids}
        except Exception:
            # Fail soft; citation metadata is optional
            pass

    return articles



def query_scholar(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """Best‑effort Google Scholar scrape (fragile by nature).

    Returns list of {title, url, snippet}. If the layout changes, returns an
    error entry instead of raising.
    """
    if BeautifulSoup is None:
        raise ImportError("beautifulsoup4 and lxml are required for query_scholar")

    url = "https://scholar.google.com/scholar"
    params = {"q": query, "hl": "en"}
    try:
        r = _http_get(url, params=params)
        soup = BeautifulSoup(r.text, "lxml")
        out: List[Dict[str, Any]] = []
        for card in soup.select("div.gs_r.gs_or.gs_scl"):
            h3 = card.select_one("h3.gs_rt a")
            snip = card.select_one("div.gs_rs")
            if h3:
                out.append(
                    {
                        "title": h3.get_text(strip=True),
                        "url": h3.get("href"),
                        "snippet": (snip.get_text(" ", strip=True) if snip else ""),
                    }
                )
            if len(out) >= max_results:
                break
        return out or [{"error": "No results parsed (layout may have changed)."}]
    except Exception as e:
        return [{"error": f"Scholar fetch failed: {e}"}]


def query_arxiv(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Search arXiv for preprints. Uses the `arxiv` package if available.

    Returns list of {title, authors, summary, pdf_url, published}.
    """
    if arxiv_py is None:
        raise ImportError("arxiv package not installed. pip install arxiv")
    _limiter.wait("arxiv")
    search = arxiv_py.Search(query=query, max_results=max_results,
                             sort_by=arxiv_py.SortCriterion.Relevance)
    client = getattr(arxiv_py, "Client", None)
    results_iter = client().results(search) if client else search.results()
    out = []
    for r in results_iter:
        published = getattr(r, "published", None)
        out.append({
            "title": r.title,
            "authors": [a.name for a in r.authors],
            "summary": _clean_whitespace(r.summary or ""),
            "pdf_url": r.pdf_url,
            "published": published.isoformat() if hasattr(published, "isoformat") else str(published),
        })
    return out


# ---------------------------------------------------------------------------
# 2) Evidence extraction
# ---------------------------------------------------------------------------

def _find_doi(url: str):
    return re.findall(r'\b10\.\d{4,9}/[-.;()/:\w]+', url)

def extract_pdf_content(doi_or_url: str, *, max_pages: Optional[int] = None) -> Dict[str, Any]:
    """Download a PDF and return extracted plain text.

    Returns {text, meta:{pages, bytes}}. Attempts extraction even if the server
    omits a PDF content-type. Requires PyPDF2.
    """
    if PyPDF2 is None:
        raise ImportError("PyPDF2 is required: pip install pypdf2")

    try:
        email = os.environ["ENTREZ_EMAIL"]
    except Exception:
        email = NCBI_EMAIL

    if _find_doi(doi_or_url):
        doi = _find_doi(doi_or_url)[0]
        raw = None
        resp = _http_get(f"https://api.unpaywall.org/v2/{doi}?email={email}", stream=True)
        fields = resp.json()
        for loc in fields['oa_locations']:
            if 'url_for_pdf' in loc:
                try:
                    pdfresp = _http_get(loc["url_for_pdf"], stream=True)
                    raw = pdfresp.content
                    if raw:
                        break
                except Exception:
                    continue
    else:
        resp = _http_get(doi_or_url, stream=True)
        raw = resp.content
    with BytesIO(raw) as fh:
        reader = PyPDF2.PdfReader(fh)
        n_pages = len(reader.pages)
        pages_to_read = range(n_pages if max_pages is None else min(max_pages, n_pages))
        chunks: List[str] = []
        for i in pages_to_read:
            try:
                pg = reader.pages[i]
                txt = pg.extract_text() or ""
                chunks.append(txt)
            except Exception:
                continue
        text = _clean_whitespace("\n".join(chunks))
    result = {"text": text, "meta": {"pages": n_pages, "bytes": len(raw)}}
    return result


def extract_url_content(url: str) -> Dict[str, Any]:
    """Fetch a webpage and strip boilerplate.

    If readability-lxml is installed, use it; otherwise fall back to BeautifulSoup
    heuristics. Returns {text, title}.
    """
    if BeautifulSoup is None:
        raise ImportError("beautifulsoup4 and lxml are required for extract_url_content")

    r = _http_get(url)
    html = r.text
    title = None
    if ReadabilityDoc is not None:
        try:
            doc = ReadabilityDoc(html)
            title = doc.short_title()
            cleaned_html = doc.summary(html_partial=True)
            soup = BeautifulSoup(cleaned_html, "lxml")
            text = _clean_whitespace(soup.get_text(" "))
            return {"text": text, "title": title}
        except Exception:
            pass

    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.get_text(strip=True) if soup.title else None)
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
        tag.decompose()
    body = soup.body or soup
    paragraphs = [p.get_text(" ", strip=True) for p in body.find_all(["p", "h1", "h2", "h3", "li"]) if p.get_text(strip=True)]
    return {"text": _clean_whitespace("\n".join(paragraphs)), "title": title}


# ---------------------------------------------------------------------------
# 3) Clinical‑genetics reasoning
# ---------------------------------------------------------------------------

def query_clinvar(variant: str) -> Dict[str, Any]:
    """Retrieve ClinVar details for a variant query (rsID or HGVS).

    Fields: title, clinical_significance, review_status, conditions, gene,
    accessions (RCV/VCV), hgvs, pubmed_pmids, allele_frequencies (if available).
    Uses NCBI E-utilities (ClinVar XML) and attempts allele frequencies via
    Variation Services (for rsIDs).
    """
    if Entrez is None:
        raise ImportError("biopython is required: pip install biopython")

    # ESearch in ClinVar
    s = _entrez_call("esearch", db="clinvar", term=variant)
    s_rec = Entrez.read(s)
    s.close()
    ids = s_rec.get("IdList", [])
    if not ids:
        return {"error": "Variant not found in ClinVar."}

    # Use first match for simplicity (minimal action space)
    uid = ids[0]
    f = _entrez_call("efetch", db="clinvar", id=uid, retmode="xml")
    x = Entrez.read(f)
    f.close()

    # ClinVar XML is verbose; pull common fields
    # Handle different XML response formats
    if hasattr(x, 'get'):
        doc = x.get("ClinVarSet", x).get("ClinVarSet", x)  # tolerate shape
    else:
        # Handle ListElement responses - use esummary instead for cleaner parsing
        doc = None
    
    title = None
    significance = None
    review_status = None
    conditions: List[str] = []
    gene = None
    hgvs_list: List[str] = []
    pubmed_pmids: List[str] = []
    accessions: Dict[str, List[str]] = {"RCV": [], "VCV": []}

    # Walk nested structure defensively - use esummary with validation disabled
    try:
        # Use esummary for cleaner structured data
        summ = _entrez_call("esummary", db="clinvar", id=uid)
        summ_rec = Entrez.read(summ, validate=False)  # Disable DTD validation
        summ.close()
        
        if "DocumentSummarySet" in summ_rec:
            ds = summ_rec["DocumentSummarySet"]["DocumentSummary"][0]
            
            # Extract title
            title = ds.get("title")
            
            # Extract clinical significance - try multiple fields due to ClinVar schema changes
            significance = None
            review_status = None
