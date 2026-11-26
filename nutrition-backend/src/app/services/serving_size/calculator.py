"""
Phase 4 — Serving Size Calculator.

The atomic operation: given one food and one nutrient target amount,
work out how many grams of that food are needed, cap that amount so
no nutrient present in the food would exceed its Upper Limit at that
quantity, then round to a realistic household measure.

Deliberately narrow scope (Single Responsibility, matching this
project's established layering): this class does NOT decide *which*
nutrients to target or *which* foods to consider — that's
`ServingSizeService`, which composes this calculator with the
existing Nutrition Intelligence Layer's output. This class only
answers "how much of this one food, to hit this one target, safely".
"""
import logging
from uuid import UUID

from app.domain.repositories.nutrient_repository import FoodNutrientRepository, NutrientRepository
from app.domain.repositories.reference_data_repository import UpperLimitRepository
from app.domain.repositories.serving_size_repository import ServingSizeRepository
from app.services.serving_size.dto import HouseholdMeasureDTO, NutrientContributionDTO, ServingSizeBreakdown

logger = logging.getLogger(__name__)

# Rounding policy for converting a raw household-unit quantity (e.g.
# 1.37 cups) into something a person would actually measure out.
# These are UX/practicality thresholds, not nutrition science facts —
# same category of "documented policy constant" as
# BiomarkerService._determine_status's borderline_margin.
_SMALL_QUANTITY_ROUNDING_STEP = 0.25  # below 1 unit: round to nearest quarter
_LARGE_QUANTITY_ROUNDING_STEP = 0.5  # 1 unit or more: round to nearest half
_MIN_PRACTICAL_QUANTITY = 0.25  # never recommend less than a quarter unit
_DISPLAY_CONTRIBUTION_PERCENT_CEILING = 999.0  # avoid absurd percentages when a food vastly overshoots a tiny target


class ServingSizeCalculator:
    """Converts one nutrient target, for one food, into a safe,
    realistic household serving."""

    def __init__(
        self,
        food_nutrient_repo: FoodNutrientRepository,
        nutrient_repo: NutrientRepository,
        serving_size_repo: ServingSizeRepository,
        upper_limit_repo: UpperLimitRepository,
    ) -> None:
        self._food_nutrient_repo = food_nutrient_repo
        self._nutrient_repo = nutrient_repo
        self._serving_size_repo = serving_size_repo
        self._upper_limit_repo = upper_limit_repo

    def calculate_for_food(
        self,
        food_id: UUID,
        food_name: str,
        target_nutrient_id: UUID,
        required_amount: float,
        gender: str,
        age_years: int,
    ) -> ServingSizeBreakdown | None:
        """
        Returns None (never a guess) if the food's IFCT composition
        doesn't actually contain the target nutrient, or contains it
        at zero/negative amount — a food that doesn't supply a
        nutrient has no serving size for it, full stop.
        """
        amount_per_100g = self._get_amount_per_100g(food_id, target_nutrient_id)
        if amount_per_100g is None or amount_per_100g <= 0:
            logger.debug(
                "Food %s has no usable composition data for nutrient %s — skipping.",
                food_id, target_nutrient_id,
            )
            return None

        nutrient = self._nutrient_repo.get_by_id(target_nutrient_id)
        if nutrient is None:
            logger.warning("Nutrient %s not found in catalog — skipping.", target_nutrient_id)
            return None

        required_grams = (required_amount / amount_per_100g) * 100

        capped_grams, capped_by_ul, ul_amount = self._apply_upper_limit_cap(
            target_nutrient_id, amount_per_100g, required_grams, gender, age_years
        )

        rounded_grams, measure = self._round_to_household_measure(food_id, capped_grams)

        supplied_amount = (rounded_grams / 100) * amount_per_100g
        contribution_percent = min(
            (supplied_amount / required_amount) * 100 if required_amount > 0 else 0.0,
            _DISPLAY_CONTRIBUTION_PERCENT_CEILING,
        )

        contribution = NutrientContributionDTO(
            nutrient_id=nutrient.id,
            nutrient_name=nutrient.name,
            unit=nutrient.unit,
            amount_per_100g=amount_per_100g,
            required_amount=required_amount,
            supplied_amount=round(supplied_amount, 3),
            contribution_percent=round(contribution_percent, 1),
            upper_limit_amount=ul_amount,
            capped_by_upper_limit=capped_by_ul,
        )

        summary = self._build_summary(food_name, contribution, rounded_grams, measure, capped_by_ul)

        return ServingSizeBreakdown(
            food_id=food_id,
            food_name=food_name,
            target_nutrient_id=target_nutrient_id,
            required_grams=round(required_grams, 2),
            rounded_grams=round(rounded_grams, 2),
            household_measure=measure,
            nutrient_contribution=contribution,
            capped_by_upper_limit=capped_by_ul,
            calculation_summary=summary,
        )

    def _get_amount_per_100g(self, food_id: UUID, nutrient_id: UUID) -> float | None:
        links = self._food_nutrient_repo.list_for_food(food_id)
        for link in links:
            if link.nutrient_id == nutrient_id:
                return float(link.amount_per_100g)
        return None

    def _apply_upper_limit_cap(
        self, nutrient_id: UUID, amount_per_100g: float, required_grams: float, gender: str, age_years: int
    ) -> tuple[float, bool, float | None]:
        """
        Requirement 7: never exceed the configured UL. If the grams
        needed to hit the RDA target would, at this food's nutrient
        density, exceed the UL for that same nutrient, cap the grams
        at the UL boundary instead — reusing UpperLimitRepository
        exactly as UpperLimitSafetyFilter does, never recomputing a UL
        value ourselves.
        """
        upper_limit = self._upper_limit_repo.get_for_nutrient(nutrient_id, gender, age_years)
        if upper_limit is None:
            return required_grams, False, None

        ul_amount = float(upper_limit.amount)
        max_safe_grams = (ul_amount / amount_per_100g) * 100

        if required_grams > max_safe_grams:
            logger.debug(
                "Capping serving for nutrient %s: %.2fg would exceed UL (%.2f%s); capped to %.2fg.",
                nutrient_id, required_grams, ul_amount, upper_limit.unit, max_safe_grams,
            )
            return max_safe_grams, True, ul_amount

        return required_grams, False, ul_amount

    def _round_to_household_measure(
        self, food_id: UUID, target_grams: float
    ) -> tuple[float, HouseholdMeasureDTO | None]:
        """
        Requirement 5+6: convert grams into a practical household
        measure, rounded to a realistic fraction of that measure.
        Falls back to plain grams (rounded to the nearest 5g) if no
        ServingSize row exists for this food — never fabricates a
        household measure that isn't in the serving_sizes dataset.
        """
        servings = self._serving_size_repo.list_for_food(food_id)
        if not servings:
            rounded_grams = max(round(target_grams / 5) * 5, 5)
            return float(rounded_grams), None

        chosen = next((s for s in servings if s.is_default), servings[0])
        gram_weight = float(chosen.gram_weight)
        if gram_weight <= 0:
            rounded_grams = max(round(target_grams / 5) * 5, 5)
            return float(rounded_grams), None

        raw_quantity = target_grams / gram_weight
        step = _SMALL_QUANTITY_ROUNDING_STEP if raw_quantity < 1 else _LARGE_QUANTITY_ROUNDING_STEP
        rounded_quantity = max(round(raw_quantity / step) * step, _MIN_PRACTICAL_QUANTITY)

        rounded_grams = rounded_quantity * gram_weight
        measure = HouseholdMeasureDTO(
            description=chosen.description,
            unit_type=chosen.unit_type,
            quantity=round(rounded_quantity, 2),
            gram_weight_per_unit=gram_weight,
            total_gram_weight=round(rounded_grams, 2),
        )
        return rounded_grams, measure

    @staticmethod
    def _build_summary(
        food_name: str,
        contribution: NutrientContributionDTO,
        rounded_grams: float,
        measure: HouseholdMeasureDTO | None,
        capped_by_ul: bool,
    ) -> str:
        measure_text = (
            f"{measure.quantity:g} x {measure.description}" if measure is not None
            else f"{rounded_grams:.0f}g"
        )
        summary = (
            f"{measure_text} of {food_name} supplies {contribution.supplied_amount:.1f}"
            f"{contribution.unit} of {contribution.nutrient_name} "
            f"({contribution.contribution_percent:.0f}% of the {contribution.required_amount:.1f}"
            f"{contribution.unit} target)."
        )
        if capped_by_ul:
            summary += (
                f" Quantity was capped below the amount needed to fully reach the target, "
                f"to stay within the Upper Limit for {contribution.nutrient_name}."
            )
        return summary
