"""Unit tests for MediScout scoring, entity gating, citation guardrails, and reporting."""
from unittest.mock import patch
import pytest

from mediscout.schema import CandidateEvidence, EvidenceContext, RepurposingBrief, CandidateDrug, EvidenceItem
from mediscout.scoring import score_from_features
from mediscout.extractor import _is_valid_drug_entity, llm_extract_candidates
from mediscout import extractor
from mediscout.reporting import brief_to_markdown
from mediscout.agent import MediScoutAgent


def test_scoring_determinism_bounds_bonus_and_harm():
    strong_human = CandidateEvidence(
        drug_name="Metformin",
        normalized_name="Metformin",
        pmids=["111", "222", "333"],
        contexts=[EvidenceContext(pmid="111", model="human", outcome="benefit")],
        mechanism_terms=["AMPK", "mTOR", "mitochondria"],
        evidence_tier="phase-2",
        entity_type="single_agent",
        confidence=0.9,
    )
    harmful = CandidateEvidence(
        drug_name="TestHarm",
        normalized_name="TestHarm",
        pmids=["111"],
        contexts=[EvidenceContext(pmid="111", model="human", outcome="harm")],
        mechanism_terms=["AMPK"],
        evidence_tier="phase-1",
        entity_type="single_agent",
        confidence=0.5,
    )
    s1 = score_from_features("Parkinson's disease", strong_human)
    s2 = score_from_features("Parkinson's disease", strong_human)
    s_harm = score_from_features("Parkinson's disease", harmful)

    assert s1 == s2
    assert 0.0 <= s1 <= 1.0
    assert 0.0 <= s_harm <= 1.0
    assert s1 > s_harm


def test_entity_gating_rejects_classes_and_devices():
    assert _is_valid_drug_entity("Metformin", "single_agent") is True
    assert _is_valid_drug_entity("Lopinavir/Ritonavir", "fixed_dose_combo") is True

    assert _is_valid_drug_entity("Statins", "single_agent") is False
    assert _is_valid_drug_entity("SGLT2 inhibitors", "single_agent") is False
    assert _is_valid_drug_entity("Hypoglycemic Agents", "drug_class") is False
    assert _is_valid_drug_entity("Liposomes", "delivery_system") is False
    assert _is_valid_drug_entity("Deep brain stimulation", "device_or_procedure") is False


def test_extractor_drops_out_of_cache_pmids():
    fake_docs = [
        {"id": "PMID:12345#c0", "metadata": {"pmid": "12345", "year": 2024, "mesh": []}, "text": "Metformin study"}
    ]
    fake_llm_resp = {
        "candidates": [
            {
                "drug_name": "Metformin",
                "normalized_name": "Metformin",
                "pmids": ["12345", "99999999"],
                "contexts": [
                    {"pmid": "12345", "model": "human", "outcome": "benefit"},
                    {"pmid": "99999999", "model": "human", "outcome": "benefit"},
                ],
                "mechanism_terms": ["AMPK"],
                "evidence_tier": "phase-2",
                "entity_type": "single_agent",
                "confidence": 0.85,
            },
            {
                "drug_name": "HallucinatedDrug",
                "normalized_name": "HallucinatedDrug",
                "pmids": ["88888888"],
                "contexts": [],
                "mechanism_terms": ["unknown"],
                "evidence_tier": "preclinical",
                "entity_type": "single_agent",
                "confidence": 0.5,
            },
            {
                "drug_name": "Statins",
                "normalized_name": "Statins",
                "pmids": ["12345"],
                "contexts": [],
                "mechanism_terms": ["HMG-CoA"],
                "evidence_tier": "phase-2",
                "entity_type": "drug_class",
                "confidence": 0.7,
            },
        ]
    }
    with patch("mediscout.extractor.chat_json", return_value=fake_llm_resp):
        res = llm_extract_candidates("Parkinson's disease", fake_docs, {"12345"})

    assert len(res) == 1
    assert res[0].normalized_name == "Metformin"
    assert res[0].pmids == ["12345"]
    assert len(res[0].contexts) == 1
    assert extractor.last_extraction_stats["dropped_out_of_cache_pmids"] >= 2
    assert extractor.last_extraction_stats["rejected_entities"] == 1
    assert extractor.last_extraction_stats["rejected_no_valid_pmid"] == 1


def test_validate_and_save_rejects_hallucinated_pmid(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ag = MediScoutAgent("Test Disease")
    ag.allowed_pmids = {"12345"}
    ag.brief = RepurposingBrief(
        disease="Test Disease",
        date_run="2026-12-23",
        method_summary="Test method",
        candidates=[
            CandidateDrug(
                drug_name="Metformin",
                mechanism_hypothesis="AMPK activation",
                rationale="Human benefit observed.",
                evidence_level="phase-2",
                score=0.85,
                citations=[
                    EvidenceItem(
                        pmid="99999999",
                        title="Fake Paper",
                        year=2025,
                        snippet="Fabricated snippet.",
                    )
                ],
            )
        ],
        limitations="Research only.",
    )
    with pytest.raises(ValueError, match="Citation guardrail violation"):
        ag._validate_and_save()
    assert ag.trace[-1]["step"] == "validate_citations"
    assert ag.trace[-1]["passed"] is False
    assert ag.trace[-1]["rejected_citations"] == 1


def test_markdown_and_json_roundtrip():
    brief = RepurposingBrief(
        disease="Parkinson's disease",
        date_run="2026-12-23",
        method_summary="Retrieved top-12 ChromaDB docs.",
        candidates=[
            CandidateDrug(
                drug_name="Epalrestat",
                mechanism_hypothesis="Activates KEAP1/Nrf2 pathway.",
                rationale="Neuroprotective in MPTP mice and MPP+ cells.",
                evidence_level="preclinical",
                score=0.5625,
                citations=[
                    EvidenceItem(
                        pmid="40301912",
                        title="Repurposing of epalrestat",
                        year=2025,
                        snippet="EPS attenuates oxidative stress.",
                        url="https://pubmed.ncbi.nlm.nih.gov/40301912/",
                    )
                ],
            )
        ],
        limitations="Not medical advice.",
    )
    md = brief_to_markdown(brief)
    assert "Epalrestat" in md
    assert "40301912" in md
    assert "not medical advice" in md.lower()
    reloaded = RepurposingBrief.model_validate_json(brief.model_dump_json())
    assert reloaded.disease == "Parkinson's disease"
