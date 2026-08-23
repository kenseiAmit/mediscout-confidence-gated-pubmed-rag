"""
Part 6.2 — Human-readable Markdown rendering.

You implement `brief_to_markdown`. The machine-readable JSON is produced elsewhere
via `RepurposingBrief.model_dump_json(...)`; this function is the readable, cited
companion report.
"""
from .schema import RepurposingBrief


def brief_to_markdown(brief: RepurposingBrief) -> str:
    """Part 6.2 — Render a `RepurposingBrief` to a Markdown string.

    Surfaces the disease and run date, method summary, ranked candidates (highest-score-first)
    with score, evidence level, mechanism hypothesis, rationale, and PMID citations,
    followed by limitations and the non-medical-advice disclaimer.
    """
    lines = [
        f"# MediScout Drug-Repurposing Brief: {brief.disease}",
        "",
        f"- **Date Run:** {brief.date_run}",
        f"- **Method Summary:** {brief.method_summary}",
        "",
        "> **Disclaimer:** Research tooling only — **not medical advice**. All claims are strictly grounded in retrieved PubMed abstracts.",
        "",
        "## Ranked Repurposing Candidates",
        "",
    ]

    ranked = sorted(brief.candidates, key=lambda c: c.score, reverse=True)
    if not ranked:
        lines.append("_No validated single-agent or fixed-dose combination candidates were extracted from the retrieved literature._")
        lines.append("")
    else:
        lines.extend([
            "| Rank | Candidate Drug | Evidence Level | Score | Supporting PMIDs |",
            "| --- | --- | --- | --- | --- |",
        ])
        for idx, cand in enumerate(ranked, start=1):
            pmid_links = ", ".join(
                f"[{ev.pmid}]({ev.url})" if ev.url else ev.pmid for ev in cand.citations
            )
            lines.append(
                f"| {idx} | **{cand.drug_name}** | `{cand.evidence_level}` | {cand.score:.4f} | {pmid_links} |"
            )
        lines.append("")

        for idx, cand in enumerate(ranked, start=1):
            lines.extend([
                f"### {idx}. {cand.drug_name}",
                f"- **Score:** {cand.score:.4f} | **Evidence Level:** `{cand.evidence_level}`",
                f"- **Mechanism Hypothesis:** {cand.mechanism_hypothesis}",
                f"- **Rationale:** {cand.rationale}",
                "- **Citations:**",
            ])
            for ev in cand.citations:
                url_part = f" ([PubMed]({ev.url}))" if ev.url else ""
                year_part = f" ({ev.year})" if ev.year else ""
                lines.append(
                    f"  - **PMID:{ev.pmid}**{year_part}{url_part} — *{ev.title}*: \"{ev.snippet}\""
                )
            lines.append("")

    lines.extend([
        "## Limitations & Scope",
        "",
        brief.limitations,
        "",
    ])
    return "\n".join(lines)
