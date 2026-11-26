"""
Phase 5 — Meal Planner.

Composes the ALREADY-EXISTING recommendation pipeline's output
(`FoodRecommendation` from the Recommendation Engine,
`ServingSizeBreakdown` from the Serving Size Calculator) into a
concrete, persisted, explainable daily/weekly meal plan across five
slots: breakfast, morning snack, lunch, evening snack, dinner.

What this service does NOT do, deliberately, to avoid duplicating
existing logic:
  - It does not re-rank or re-score foods (`FoodRecommendation.score`
    is used as-is).
  - It does not recompute quantities or household measures
    (`ServingSizeBreakdown` is used as-is).
  - It does not re-check allergies, religious restrictions, lifestyle
    restrictions, or pregnancy safety — the caller is expected to have
    generated `recommendations` via the (unmodified) Recommendation
    Engine using a `UserNutritionContext` that already encodes those;
    re-checking them here would duplicate `AllergenSafetyFilter` /
    `ReligiousRestrictionFilter` / `LifestyleRestrictionFilter` /
    `PregnancySafetyFilter`.
  - It does not re-fetch or re-apply nutrient interaction data — that
    is already folded into `FoodRecommendation.score`/`.reasons`/
    `.confidence` by the existing pipeline.

What this service DOES newly apply — disease-specific rules
(`ConditionNutrientRule` / `ConditionFoodRule` via
`MedicalConditionRepository`). This was found, during Phase 5's
required pre-implementation inspection, to be defined in the database
and modeled in the domain layer but **never actually consulted by any
existing code path** (`MedicalContraindicationFilter` only checks
`DietaryTag` rows, a different mechanism). Since the project owner's
Phase 5 requirements explicitly call for disease-specific rules to be
respected, and nothing else applies them, applying them here — without
touching the Recommendation Engine or Serving Size Calculator — is the
correct place to close that gap, not a duplication of anything.
"""
import logging
from datetime import date
from uuid import UUID

from app.domain.repositories.condition_and_alias_repository import MedicalConditionRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.meal_plan_repository import MealPlanRepository
from app.infrastructure.db.models.future import MealPlan, MealPlanItem
from app.services.meal_planner.dto import MEAL_SLOTS, MealPlanDTO, MealPlanExclusionDTO, MealPlanItemDTO
from app.services.nutrition_intelligence.dto import FoodRecommendation
from app.services.serving_size.dto import ServingSizeBreakdown

logger = logging.getLogger(__name__)

# Slot fill priority when there are fewer than 5 distinct candidates
# for a day — main meals first, snacks only if there's surplus. A
# UX/practicality heuristic, not a nutrition-science fact — same
# documented-policy-constant category as the Serving Size
# Calculator's rounding steps.
_SLOT_FILL_PRIORITY = ["lunch", "dinner", "breakfast", "morning_snack", "evening_snack"]


class MealPlannerService:
    """Schedules recommendation-engine output + serving-size
    breakdowns into a concrete, persisted meal plan."""

    def __init__(
        self,
        medical_condition_repo: MedicalConditionRepository,
        food_repo: FoodRepository,
        meal_plan_repo: MealPlanRepository,
    ) -> None:
        self._medical_condition_repo = medical_condition_repo
        self._food_repo = food_repo
        self._meal_plan_repo = meal_plan_repo

    def generate_meal_plan(
        self,
        user_id: UUID,
        recommendations: list[FoodRecommendation],
        serving_breakdowns: list[ServingSizeBreakdown],
        start_date: date,
        duration_days: int,
        medical_conditions: list[str] | None = None,
    ) -> MealPlanDTO:
        """
        Requirement 1+2: accepts recommendation-engine output and
        serving-size breakdowns as-is. Requirement 4 (disease-specific
        rules): applied here via `medical_conditions` (names looked up
        against the `MedicalCondition` catalog — see the module
        docstring's note that this is a currently-separate identifier
        space from `UserNutritionContext.medical_conditions`, which is
        DietaryTag-based; flagged in HANDOFF.md as a known
        inconsistency to reconcile in a later phase, not silently
        merged here).
        """
        score_by_food_id = {r.food_id: r.score for r in recommendations}
        reasons_by_food_id = {r.food_id: r.reasons for r in recommendations}

        safe_breakdowns, excluded = self._apply_disease_rules(
            serving_breakdowns, medical_conditions or []
        )

        items = self._schedule(safe_breakdowns, score_by_food_id, reasons_by_food_id, duration_days)

        meal_plan = MealPlan(user_id=user_id, start_date=start_date, duration_days=duration_days, status="draft")
        meal_plan.items = [
            MealPlanItem(
                food_id=item.food_id,
                day_number=item.day_number,
                meal_time=item.meal_time,
                quantity_grams=item.quantity_grams,
            )
            for item in items
        ]
        saved_plan = self._meal_plan_repo.add(meal_plan)

        return MealPlanDTO(
            meal_plan_id=saved_plan.id,
            user_id=user_id,
            start_date=start_date,
            duration_days=duration_days,
            status=saved_plan.status,
            items=items,
            excluded=excluded,
        )

    # --- Disease rule application (the genuinely new logic this phase adds) ---

    def _apply_disease_rules(
        self, breakdowns: list[ServingSizeBreakdown], medical_conditions: list[str]
    ) -> tuple[list[ServingSizeBreakdown], list[MealPlanExclusionDTO]]:
        if not medical_conditions:
            return breakdowns, []

        avoid_food_ids: set[UUID] = set()
        avoid_category_ids: set[UUID] = set()
        nutrient_limits: dict[UUID, float] = {}  # nutrient_id -> max_amount (tightest wins)

        for condition_name in medical_conditions:
            condition = self._medical_condition_repo.get_by_name(condition_name)
            if condition is None:
                logger.warning("Unknown medical condition '%s' — no rules applied for it.", condition_name)
                continue

            for food_rule in self._medical_condition_repo.get_food_rules(condition.id):
                if food_rule.rule_type != "avoid":
                    continue
                if food_rule.food_id is not None:
                    avoid_food_ids.add(food_rule.food_id)
                elif food_rule.food_category_id is not None:
                    avoid_category_ids.add(food_rule.food_category_id)

            for nutrient_rule in self._medical_condition_repo.get_nutrient_rules(condition.id):
                if nutrient_rule.rule_type not in ("limit", "avoid") or nutrient_rule.max_amount is None:
                    continue
                max_amount = float(nutrient_rule.max_amount)
                existing = nutrient_limits.get(nutrient_rule.nutrient_id)
                if existing is None or max_amount < existing:
                    nutrient_limits[nutrient_rule.nutrient_id] = max_amount

        safe: list[ServingSizeBreakdown] = []
        excluded: list[MealPlanExclusionDTO] = []

        for breakdown in breakdowns:
            if breakdown.food_id in avoid_food_ids:
                excluded.append(MealPlanExclusionDTO(
                    food_id=breakdown.food_id, food_name=breakdown.food_name,
                    reason="Excluded by a disease-specific food rule for one of the stated conditions.",
                ))
                continue

            if avoid_category_ids:
                food = self._food_repo.get_by_id(breakdown.food_id)
                if food is not None and food.category_id in avoid_category_ids:
                    excluded.append(MealPlanExclusionDTO(
                        food_id=breakdown.food_id, food_name=breakdown.food_name,
                        reason="Excluded because its food category is restricted for one of the stated conditions.",
                    ))
                    continue

            limit = nutrient_limits.get(breakdown.target_nutrient_id)
            if limit is not None and breakdown.nutrient_contribution.supplied_amount > limit:
                excluded.append(MealPlanExclusionDTO(
                    food_id=breakdown.food_id, food_name=breakdown.food_name,
                    reason=(
                        f"Excluded: the computed serving supplies more "
                        f"{breakdown.nutrient_contribution.nutrient_name} than the "
                        f"disease-specific limit ({limit}{breakdown.nutrient_contribution.unit})."
                    ),
                ))
                continue

            safe.append(breakdown)

        return safe, excluded

    # --- Scheduling across days and meal slots (requirements 3, 5, 6) ---

    def _schedule(
        self,
        breakdowns: list[ServingSizeBreakdown],
        score_by_food_id: dict[UUID, float],
        reasons_by_food_id: dict[UUID, list],
        duration_days: int,
    ) -> list[MealPlanItemDTO]:
        if not breakdowns:
            logger.debug("No safe serving-size breakdowns available — meal plan will have no items.")
            return []

        # Highest-scored candidates first — reuses the recommendation
        # engine's own ranking, never recomputed.
        ranked = sorted(breakdowns, key=lambda b: score_by_food_id.get(b.food_id, 0.0), reverse=True)

        items: list[MealPlanItemDTO] = []
        for day_number in range(1, duration_days + 1):
            # Rotate the starting point by one candidate each day so a
            # short candidate list still produces day-to-day variety
            # across a week, rather than repeating the exact same
            # assignment. (Offsetting by len(MEAL_SLOTS) instead of 1
            # was tried first but repeats whenever len(ranked) evenly
            # divides len(MEAL_SLOTS) — caught by hand-tracing the
            # multi-day test before this was ever run.)
            offset = (day_number - 1) % len(ranked)
            rotated = ranked[offset:] + ranked[:offset]

            chosen: list[ServingSizeBreakdown] = []
            seen_food_ids: set[UUID] = set()
            for candidate in rotated:
                if len(chosen) >= len(MEAL_SLOTS):
                    break
                if candidate.food_id in seen_food_ids:
                    continue  # requirement 6: avoid duplicate foods within a day where practical
                chosen.append(candidate)
                seen_food_ids.add(candidate.food_id)

            items.extend(self._assign_to_slots(chosen, day_number, reasons_by_food_id))

        return items

    @staticmethod
    def _assign_to_slots(
        chosen: list[ServingSizeBreakdown],
        day_number: int,
        reasons_by_food_id: dict[UUID, list],
    ) -> list[MealPlanItemDTO]:
        """Requirement 5: realistic distribution — largest computed
        quantities go to main meals, smallest to snack slots. Ordered
        so that when there are FEWER than 5 distinct candidates for a
        day, main meals (lunch, dinner, breakfast) are filled before
        snacks — a day with 3 foods should get 3 real meals, not 2
        snacks and 1 meal. Never fabricates a slot with no candidate:
        any slot beyond the number of available candidates is simply
        omitted."""
        by_quantity_desc = sorted(chosen, key=lambda b: b.rounded_grams, reverse=True)

        items: list[MealPlanItemDTO] = []
        for slot, breakdown in zip(_SLOT_FILL_PRIORITY, by_quantity_desc):
            items.append(MealPlanItemDTO(
                food_id=breakdown.food_id,
                food_name=breakdown.food_name,
                day_number=day_number,
                meal_time=slot,
                quantity_grams=breakdown.rounded_grams,
                household_measure=breakdown.household_measure,
                target_nutrient_id=breakdown.target_nutrient_id,
                nutrient_contribution=breakdown.nutrient_contribution,
                reasons=reasons_by_food_id.get(breakdown.food_id, []),
            ))
        return items
