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
