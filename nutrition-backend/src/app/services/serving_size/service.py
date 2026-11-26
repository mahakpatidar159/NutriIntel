"""
Phase 4 — Serving Size Service.

Orchestrator that composes the ALREADY-EXISTING recommendation
pipeline's output with `ServingSizeCalculator`. This is the file that
satisfies "reuse the existing recommendation engine... do not
duplicate recommendation logic": it takes `FoodRecommendation` and
`NutrientPriority` objects exactly as `NutritionRecommendationService`
already produces them (no re-declaration, no re-scoring, no
re-ranking) and turns them into servings.

Only "increase" direction priorities are sized here. "limit"
priorities are the ranking engine's `UpperLimitSafetyFilter` /
`MedicalContraindicationFilter` concern already — this service does
not duplicate that logic by trying to compute a "serving size to stay
under a limit", which is a different, already-solved problem.
"""
import logging
from uuid import UUID

from app.domain.repositories.reference_data_repository import RDARepository
from app.services.nutrition_intelligence.dto import FoodRecommendation, NutrientPriority
from app.services.serving_size.calculator import ServingSizeCalculator
from app.services.serving_size.dto import ServingSizeBreakdown

logger = logging.getLogger(__name__)


class ServingSizeService:
    """Turns the recommendation engine's ranked foods into practical,
    safe household servings sized against RDA targets."""

    def __init__(self, calculator: ServingSizeCalculator, rda_repo: RDARepository) -> None:
        self._calculator = calculator
        self._rda_repo = rda_repo

    def build_servings(
        self,
        recommendations: list[FoodRecommendation],
        nutrient_priorities: list[NutrientPriority],
        gender: str,
        age_years: int,
    ) -> list[ServingSizeBreakdown]:
        """
        For every "increase" nutrient priority with a known RDA
        target, and every recommended food, computes a serving size
        breakdown. Foods that don't actually contain the target
        nutrient are silently skipped (ServingSizeCalculator returns
        None for them) — never fabricated.
        """
        breakdowns: list[ServingSizeBreakdown] = []

        increase_priorities = [p for p in nutrient_priorities if p.direction == "increase"]
        if not increase_priorities:
            logger.debug("No 'increase' nutrient priorities supplied — nothing to size servings for.")
            return breakdowns

        for priority in increase_priorities:
            required_amount = self._resolve_required_amount(priority.nutrient_id, gender, age_years)
            if required_amount is None:
                logger.warning(
                    "No RDA found for nutrient %s (gender=%s, age=%s) — cannot size servings, skipping.",
                    priority.nutrient_id, gender, age_years,
                )
                continue

            for recommendation in recommendations:
                breakdown = self._calculator.calculate_for_food(
                    food_id=recommendation.food_id,
                    food_name=recommendation.food_name,
                    target_nutrient_id=priority.nutrient_id,
                    required_amount=required_amount,
                    gender=gender,
                    age_years=age_years,
                )
                if breakdown is not None:
                    breakdowns.append(breakdown)

        return breakdowns

    def _resolve_required_amount(self, nutrient_id: UUID, gender: str, age_years: int) -> float | None:
        rda = self._rda_repo.get_for_nutrient(nutrient_id, gender, age_years)
        if rda is None:
            return None
        return float(rda.amount)
