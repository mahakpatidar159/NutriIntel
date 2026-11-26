"""
DTOs for Phase 4: Serving Size Calculator.

Pure input/output value objects — none of these correspond to a new
database table. They compose the *existing* Nutrition Intelligence
Layer DTOs (`NutrientPriority`, `FoodRecommendation`) rather than
re-declaring parallel concepts, per the project owner's explicit
"do not duplicate recommendation logic" instruction.
"""
from uuid import UUID

from pydantic import BaseModel, Field


class NutrientContributionDTO(BaseModel):
    """How much of one target nutrient a computed serving supplies."""

    nutrient_id: UUID
    nutrient_name: str
    unit: str
    amount_per_100g: float
    required_amount: float  # the RDA-derived target this was sized against
    supplied_amount: float  # what the *rounded* serving actually supplies
    contribution_percent: float = Field(
        description="supplied_amount / required_amount * 100, capped at a sane display ceiling upstream"
    )
    upper_limit_amount: float | None = None
    capped_by_upper_limit: bool = False


class HouseholdMeasureDTO(BaseModel):
    """The practical, real-world way to serve the computed quantity."""

    description: str  # e.g. "1 cup chopped", from ServingSize.description
    unit_type: str  # household_measure | metric | count
    quantity: float  # e.g. 1.5 -> "1.5 cups"
    gram_weight_per_unit: float
    total_gram_weight: float


class ServingSizeBreakdown(BaseModel):
    """
    Full explainable output for one (food, target nutrient) pair —
    the atomic unit the Serving Size Calculator produces. Satisfies
    the project owner's requirement 8: food, nutrient contribution,
    required quantity, household measure, calculation summary.
    """

    food_id: UUID
    food_name: str
    target_nutrient_id: UUID
    required_grams: float  # before rounding to a household measure
    rounded_grams: float  # after rounding — what the household measure represents
    household_measure: HouseholdMeasureDTO | None = None
    nutrient_contribution: NutrientContributionDTO
    capped_by_upper_limit: bool
    calculation_summary: str
