"""
Concrete SafetyFilter implementations. Each is a small, independently
testable rule — adding a new hard constraint means adding a new class
here and registering it with FoodRankingEngine, never editing the
others (Open/Closed Principle).
"""
from uuid import UUID

from app.services.nutrition_intelligence.dto import (
    FoodCandidate,
    ReasonType,
    RecommendationReason,
    UserNutritionContext,
)


class AllergenSafetyFilter:
    def check(self, candidate: FoodCandidate, context: UserNutritionContext) -> RecommendationReason | None:
        if not context.allergen_tags:
            return None
        for tag in candidate.dietary_tags:
            if tag.category == "allergen" and tag.presence == "contains" and tag.name in context.allergen_tags:
                return RecommendationReason(
                    type=ReasonType.SAFETY_EXCLUSION,
                    message=f"Excluded: contains allergen '{tag.name}'",
                    score_contribution=0.0,
                )
        return None


class ReligiousRestrictionFilter:
    def check(self, candidate: FoodCandidate, context: UserNutritionContext) -> RecommendationReason | None:
        if not context.religious_restrictions:
            return None
        certified_names = {t.name for t in candidate.dietary_tags if t.presence == "certified"}
        for restriction in context.religious_restrictions:
            # A food is excluded only if the restriction requires
            # certification (e.g. "halal") and the food is NOT
            # certified for it — absence of data is treated as
            # non-compliant rather than silently assumed safe.
            if restriction not in certified_names:
                return RecommendationReason(
                    type=ReasonType.SAFETY_EXCLUSION,
                    message=f"Excluded: not certified '{restriction}'",
                    score_contribution=0.0,
                )
        return None


class LifestyleRestrictionFilter:
    def check(self, candidate: FoodCandidate, context: UserNutritionContext) -> RecommendationReason | None:
        if not context.lifestyle_restrictions:
            return None
        violating = {
            t.name for t in candidate.dietary_tags if t.category == "lifestyle" and t.presence == "contains"
        }
        for restriction in context.lifestyle_restrictions:
            if restriction in violating:
                return RecommendationReason(
                    type=ReasonType.SAFETY_EXCLUSION,
                    message=f"Excluded: conflicts with lifestyle restriction '{restriction}'",
                    score_contribution=0.0,
                )
        return None


class PregnancySafetyFilter:
    def check(self, candidate: FoodCandidate, context: UserNutritionContext) -> RecommendationReason | None:
        if not (context.is_pregnant or context.is_lactating):
            return None
        for tag in candidate.dietary_tags:
            if tag.category == "pregnancy_safety" and tag.presence == "contains":
                return RecommendationReason(
                    type=ReasonType.SAFETY_EXCLUSION,
                    message=f"Excluded: flagged unsafe in pregnancy/lactation ('{tag.name}')",
                    score_contribution=0.0,
                )
        return None


class MedicalContraindicationFilter:
    def check(self, candidate: FoodCandidate, context: UserNutritionContext) -> RecommendationReason | None:
        if not context.medical_conditions:
            return None
        for tag in candidate.dietary_tags:
            if (
                tag.category == "medical_contraindication"
                and tag.presence == "contains"
                and tag.name in context.medical_conditions
            ):
                return RecommendationReason(
                    type=ReasonType.SAFETY_EXCLUSION,
                    message=f"Excluded: contraindicated for condition '{tag.name}'",
                    score_contribution=0.0,
                )
        return None


class UpperLimitSafetyFilter:
    """
    Not a hard exclusion — foods rarely single-handedly blow past a
    UL — but flags candidates whose contribution toward a
    'limit intake' nutrient priority is large relative to that
    nutrient's UL, so the explanation surfaces the caution even
    though the food isn't excluded outright.
    """

    def __init__(self, upper_limits_by_nutrient: dict[UUID, float], caution_threshold_percent: float = 30.0) -> None:
        self._upper_limits = upper_limits_by_nutrient
        self._threshold = caution_threshold_percent

    def check(self, candidate: FoodCandidate, context: UserNutritionContext) -> RecommendationReason | None:
        for priority in context.nutrient_priorities:
            if priority.direction != "limit":
                continue
            ul = self._upper_limits.get(priority.nutrient_id)
            amount = candidate.nutrient_amounts.get(priority.nutrient_id)
            if ul is None or amount is None or ul == 0:
                continue
            pct_of_ul = (amount / ul) * 100
            if pct_of_ul >= self._threshold:
                return RecommendationReason(
                    type=ReasonType.UPPER_LIMIT_CAUTION,
                    nutrient_id=priority.nutrient_id,
                    message=f"Caution: provides {pct_of_ul:.0f}% of the daily upper limit per 100g",
                    score_contribution=0.0,
                )
        return None
