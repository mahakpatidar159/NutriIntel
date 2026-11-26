"""
Task 5: Food Ranking architecture — the orchestrator.

Two-stage pipeline, deliberately kept separate (Single Responsibility):

  Stage 1 — Safety filters (hard, deterministic, never ML)
  Stage 2 — Scoring strategy (soft, pluggable — see ports.py)

`FoodRankingEngine` depends only on the `SafetyFilter` and
`FoodRankingStrategy` abstractions (Dependency Inversion), so it never
changes when a filter is added or the strategy is swapped for an ML
model — only the list of filters passed to its constructor, or the
strategy instance, changes at the composition root (api/deps.py).
"""
from app.services.nutrition_intelligence.dto import (
    FoodCandidate,
    FoodScoreBreakdown,
    RecommendationReason,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.ranking.ports import FoodRankingStrategy, SafetyFilter


class RankedCandidate:
    """Internal result shape: either excluded (with the reason) or
    scored (with a full breakdown plus any non-exclusion cautions)."""

    def __init__(
        self,
        candidate: FoodCandidate,
        excluded: bool,
        exclusion_reason: RecommendationReason | None = None,
        score_breakdown: FoodScoreBreakdown | None = None,
        caution_reasons: list[RecommendationReason] | None = None,
    ) -> None:
        self.candidate = candidate
        self.excluded = excluded
        self.exclusion_reason = exclusion_reason
        self.score_breakdown = score_breakdown
        self.caution_reasons = caution_reasons or []


class FoodRankingEngine:
    def __init__(self, safety_filters: list[SafetyFilter], ranking_strategy: FoodRankingStrategy) -> None:
        self._safety_filters = safety_filters
        self._strategy = ranking_strategy

    def rank(
        self,
        candidates: list[FoodCandidate],
        context: UserNutritionContext,
        bioavailability_by_nutrient: dict,
        interactions_by_nutrient: dict,
        additional_filters: list[SafetyFilter] | None = None,
    ) -> list[RankedCandidate]:
        """
        `additional_filters` covers safety rules that need per-request
        data unavailable at construction time (e.g. UpperLimitSafetyFilter,
        whose thresholds depend on the caller's gender/age) — passed in
        per call rather than mutating `self._safety_filters`, so the
        engine instance stays stateless and safe to share/reuse across
        concurrent requests.
        """
        results: list[RankedCandidate] = []
        active_filters = self._safety_filters + (additional_filters or [])

        for candidate in candidates:
            exclusion_reason, caution_reasons = self._apply_safety_filters(candidate, context, active_filters)
            if exclusion_reason is not None:
                results.append(RankedCandidate(candidate, excluded=True, exclusion_reason=exclusion_reason))
                continue

            breakdown = self._strategy.score(
                candidate, context, bioavailability_by_nutrient, interactions_by_nutrient
            )
            results.append(
                RankedCandidate(
                    candidate, excluded=False, score_breakdown=breakdown, caution_reasons=caution_reasons
                )
            )

        # Sort scored (non-excluded) candidates by total_score, descending.
        scored = [r for r in results if not r.excluded]
        scored.sort(key=lambda r: r.score_breakdown.total_score, reverse=True)
        excluded = [r for r in results if r.excluded]
        return scored + excluded

    def _apply_safety_filters(
        self, candidate: FoodCandidate, context: UserNutritionContext, filters: list[SafetyFilter]
    ) -> tuple[RecommendationReason | None, list[RecommendationReason]]:
        cautions: list[RecommendationReason] = []
        for safety_filter in filters:
            reason = safety_filter.check(candidate, context)
            if reason is None:
                continue
            if reason.type.value == "safety_exclusion":
                return reason, cautions
            cautions.append(reason)  # e.g. UPPER_LIMIT_CAUTION — doesn't exclude
        return None, cautions
