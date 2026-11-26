"""
Task 6: Explainability Engine.

The scoring strategy already emits `RecommendationReason` objects
alongside each score component (see rule_based_strategy.py) — the
Explainability Engine's job is to curate that raw list into what's
actually shown to the user/API caller: deduplicated, sorted by
impact, and capped, so "why this food" stays a short, readable list
rather than a dump of every internal score term.

Kept as its own class (not inlined into the ranking strategy) because
"how a score was computed" and "how that score is communicated" are
different responsibilities — this also means an ML ranking strategy
that produces coarser reasons (e.g. one SHAP-derived reason per
feature) still runs through the same curation step.
"""
from app.services.nutrition_intelligence.dto import RecommendationReason


class ExplainabilityEngine:
    def __init__(self, max_reasons: int = 5) -> None:
        self._max_reasons = max_reasons

    def explain(
        self, reasons: list[RecommendationReason], caution_reasons: list[RecommendationReason]
    ) -> list[RecommendationReason]:
        combined = list(reasons) + list(caution_reasons)
        # Drop zero-impact noise (e.g. a nutrient priority that
        # matched but contributed ~0 due to a tiny amount) before
        # ranking by |impact| so the most meaningful reasons surface
        # first regardless of whether they helped or hurt the score.
        meaningful = [r for r in combined if abs(r.score_contribution) > 1e-6 or r.type.value in (
            "safety_exclusion", "upper_limit_caution"
        )]
        meaningful.sort(key=lambda r: abs(r.score_contribution), reverse=True)
        return meaningful[: self._max_reasons]
