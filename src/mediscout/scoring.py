"""
Part 5 — Deterministic scoring & ranking.

You implement `score_from_features`. It must be PURE and deterministic (no LLM calls,
no randomness) so runs are reproducible. All tunable numbers live in `config.yaml` —
read them from the dicts loaded below rather than hard-coding values.

The score blends the signals the project spec lists (evidence tier, model × outcome,
mechanism coverage, evidence volume, extractor confidence) with an optional bonus for
human-benefit evidence at phase-2 or higher.
"""
from .schema import CandidateEvidence
from .config import load_settings

# GIVEN: the tunable weights from config.yaml (scoring section). Use these.
_S = load_settings().scoring
EVIDENCE_WEIGHTS = _S["evidence_weights"]   # evidence_tier  -> strength
MODEL_WEIGHTS    = _S["model_weights"]      # human/animal/in_vitro -> preference
OUTCOME_WEIGHTS  = _S["outcome_weights"]    # benefit/mixed/no_effect/harm -> utility
W                = _S["weights"]            # blend coefficients: tier/quality/mechanism/volume/confidence
BONUS            = _S["bonus"].get("human_benefit_phase2plus", 0.2)


def score_from_features(disease: str, c: CandidateEvidence) -> float:
    """Part 5.1 — Return a deterministic score in [0.0, 1.0] for candidate `c`.

    Combines:
      1. evidence_tier strength via EVIDENCE_WEIGHTS
      2. study quality proxy: mean(MODEL_WEIGHTS[model] * OUTCOME_WEIGHTS[outcome]),
         preserving negative utility for 'harm' outcomes
      3. mechanism coverage: unique mechanism terms / 3 (capped at 1.0)
      4. evidence volume: unique supporting PMIDs / 3 (capped at 1.0)
      5. extractor confidence in [0, 1]
    Plus BONUS when evidence_tier is phase-2/phase-3 and at least one context shows
    human benefit. Final score is clamped to [0.0, 1.0] and rounded to 4 decimals.
    """
    _ = disease  # pure feature-based scoring; kept in signature for interface compatibility

    tier_score = float(EVIDENCE_WEIGHTS.get(c.evidence_tier, 0.2))

    if c.contexts:
        ctx_vals = [
            float(MODEL_WEIGHTS.get(ctx.model, 0.3)) * float(OUTCOME_WEIGHTS.get(ctx.outcome, 0.1))
            for ctx in c.contexts
        ]
        quality_score = sum(ctx_vals) / len(ctx_vals)
    else:
        quality_score = 0.2

    unique_mechs = {t.strip().lower() for t in c.mechanism_terms if t and t.strip()}
    mech_score = min(1.0, len(unique_mechs) / 3.0)

    unique_pmids = {p.strip() for p in c.pmids if p and p.strip()}
    vol_score = min(1.0, len(unique_pmids) / 3.0)

    conf_score = max(0.0, min(1.0, float(c.confidence)))

    score = (
        float(W.get("tier", 0.30)) * tier_score
        + float(W.get("quality", 0.25)) * quality_score
        + float(W.get("mechanism", 0.20)) * mech_score
        + float(W.get("volume", 0.15)) * vol_score
        + float(W.get("confidence", 0.10)) * conf_score
    )

    has_human_benefit = any(
        ctx.model == "human" and ctx.outcome == "benefit" for ctx in c.contexts
    )
    if c.evidence_tier in {"phase-2", "phase-3"} and has_human_benefit:
        score += float(BONUS)

    bounded = max(0.0, min(1.0, score))
    return round(bounded, 4)
