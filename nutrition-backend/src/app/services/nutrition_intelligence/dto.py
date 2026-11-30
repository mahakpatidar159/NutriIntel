"""
Data shapes used across the Nutrition Intelligence Layer. Two kinds:

- Persistence-backed DTOs (mirror DB rows, `from_attributes=True`)
- Pure input/output value objects for the ranking workflow
  (UserNutritionContext, FoodCandidate, ...) — these do NOT
  correspond to tables. User profile, allergies, and medical
  conditions are runtime inputs supplied by the caller for now
  (auth/user-profile persistence is explicitly out of scope), so the
  ranking engine is designed against a context object rather than a
  `User` row.
"""
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Biomarker interpretation
# ---------------------------------------------------------------------------

class BiomarkerReading(BaseModel):
    """One reported lab value, as input to the interpreter."""
    biomarker_id: UUID
    value: float


class NutrientSignal(BaseModel):
    """
    Output of mapping an abnormal biomarker reading onto a nutrient:
    "this evidence suggests the user may be deficient/excess in this
    nutrient, with this much confidence." Multiple biomarkers can
    produce signals for the same nutrient (e.g. both low Hemoglobin
    and low Ferritin -> Iron); the interpreter aggregates them.
    """
    nutrient_id: UUID
    nutrient_name: str
    signal: str  # "deficiency" | "excess"
    # Aggregated 0-1 strength across all contributing biomarkers.
    strength: float
    contributing_biomarkers: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Nutrient Knowledge Base
# ---------------------------------------------------------------------------

class SymptomDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    symptom: str
    severity: str
    description: str | None = None


class BioavailabilityDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    chemical_form: str | None = None
    food_category_id: UUID | None = None
    bioavailability_percent: float
    absorption_notes: str | None = None


class ReferenceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    citation: str
    url: str | None = None
    source_type: str


class FoodSourceDTO(BaseModel):
    """A food ranked as a source of a nutrient — derived from
    food_nutrients, not a separate curated table (avoids two sources
    of truth for the same fact)."""
    food_id: UUID
    food_name: str
    amount_per_100g: float
    unit: str


class NutrientProfileDTO(BaseModel):
    """The full Nutrient Knowledge Base entry for one nutrient —
    the aggregate task 3 asks for, assembled by NutrientKnowledgeService."""
    nutrient_id: UUID
    nutrient_name: str
    unit: str
    nutrient_type: str
    rda_amount: float | None = None
    rda_unit: str | None = None
    upper_limit_amount: float | None = None
    upper_limit_unit: str | None = None
    deficiency_symptoms: list[SymptomDTO] = Field(default_factory=list)
    excess_symptoms: list[SymptomDTO] = Field(default_factory=list)
    bioavailability_profiles: list[BioavailabilityDTO] = Field(default_factory=list)
    top_food_sources: list[FoodSourceDTO] = Field(default_factory=list)
    references: list[ReferenceDTO] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Interactions
# ---------------------------------------------------------------------------

class InteractionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    interaction_type: str
    absorption_modifier_percent: float | None = None
    effect_description: str
    counterpart_name: str  # resolved nutrient or substance name


# ---------------------------------------------------------------------------
# Ranking context (runtime inputs — not persisted tables)
# ---------------------------------------------------------------------------

class NutrientPriority(BaseModel):
    """One nutrient the ranking engine should optimize for, and how
    strongly, and in which direction (increase intake vs. limit it)."""
    nutrient_id: UUID
    direction: str  # "increase" | "limit"
    weight: float = 1.0  # relative importance, e.g. from signal strength


def _normalise_names(values: list[str]) -> list[str]:
    return [str(v).strip().lower().replace(" ", "_").replace("-", "_") for v in values]


class UserNutritionContext(BaseModel):
    """
    Everything the Food Ranking Engine needs about the person, passed
    in per-request. No fields here are read from a `users` table —
    that integration point is intentionally deferred to the
    auth/profile phase; this model is the seam it will plug into.
    """
    gender: str
    age_years: int
    is_pregnant: bool = False
    is_lactating: bool = False
    medical_conditions: list[str] = Field(default_factory=list)   # e.g. ["ckd", "diabetes"]
    allergen_tags: list[str] = Field(default_factory=list)        # e.g. ["peanut", "shellfish"]
    religious_restrictions: list[str] = Field(default_factory=list)  # e.g. ["halal", "kosher"]
    lifestyle_restrictions: list[str] = Field(default_factory=list)  # e.g. ["vegan"]

    @field_validator("allergen_tags", mode="before")
    @classmethod
    def _check_allergens(cls, v):
        from app.infrastructure.ingestion.dietary_tags.rules import SUPPORTED_ALLERGENS
        names = _normalise_names(v or [])
        unknown = [n for n in names if n not in SUPPORTED_ALLERGENS]
        if unknown:
            # An unsupported name would silently filter nothing — i.e. look safe
            # while not being safe — so refuse it loudly instead.
            raise ValueError(f"unsupported allergen(s) {unknown}; supported: {list(SUPPORTED_ALLERGENS)}")
        return names

    @field_validator("lifestyle_restrictions", mode="before")
    @classmethod
    def _check_lifestyle(cls, v):
        from app.infrastructure.ingestion.dietary_tags.rules import SUPPORTED_LIFESTYLE_RESTRICTIONS
        names = _normalise_names(v or [])
        unknown = [n for n in names if n not in SUPPORTED_LIFESTYLE_RESTRICTIONS]
        if unknown:
            raise ValueError(f"unsupported lifestyle restriction(s) {unknown}; supported: {list(SUPPORTED_LIFESTYLE_RESTRICTIONS)}")
        return names
    disliked_food_ids: list[UUID] = Field(default_factory=list)
    preferred_food_ids: list[UUID] = Field(default_factory=list)
    nutrient_priorities: list[NutrientPriority] = Field(default_factory=list)


class DietaryTagInfo(BaseModel):
    """Presence matters: 'gluten'+contains excludes on allergy;
    'halal'+certified satisfies a religious restriction. Safety
    filters branch on this, not just the tag name."""
    name: str
    category: str  # allergen | religious | lifestyle | medical_contraindication | pregnancy_safety
    presence: str  # contains | free_of | certified


class FoodCandidate(BaseModel):
    """A food plus the data the ranking engine needs about it —
    assembled by the orchestrator from FoodRepository /
    FoodNutrientRepository / DietaryTagRepository before scoring."""
    food_id: UUID
    name: str
    category_id: UUID | None = None
    nutrient_amounts: dict[UUID, float] = Field(default_factory=dict)  # nutrient_id -> amount/100g
    dietary_tags: list[DietaryTagInfo] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Explainability & confidence
# ---------------------------------------------------------------------------

class ReasonType(str, Enum):
    NUTRIENT_MATCH = "nutrient_match"
    BIOAVAILABILITY_BONUS = "bioavailability_bonus"
    INTERACTION_BONUS = "interaction_bonus"
    INTERACTION_PENALTY = "interaction_penalty"
    PREFERENCE_MATCH = "preference_match"
    SAFETY_EXCLUSION = "safety_exclusion"
    UPPER_LIMIT_CAUTION = "upper_limit_caution"


class RecommendationReason(BaseModel):
    """One structured, human-readable reason contributing to a
    recommendation — the atomic unit the Explainability Engine emits."""
    type: ReasonType
    nutrient_id: UUID | None = None
    message: str
    score_contribution: float


class FoodScoreBreakdown(BaseModel):
    """Raw scoring output from a FoodRankingStrategy, before
    explanation text or confidence are attached."""
    food_id: UUID
    total_score: float
    nutrient_match_score: float
    bioavailability_score: float
    interaction_score: float
    preference_score: float
    reasons: list[RecommendationReason] = Field(default_factory=list)


class ConfidenceBreakdown(BaseModel):
    """Structured confidence components, not just a bare number —
    lets the API/UI show *why* confidence is low (e.g. missing
    bioavailability data)."""
    overall: float
    data_completeness: float
    signal_strength: float
    interaction_data_availability: float


class FoodRecommendation(BaseModel):
    """Final ranked output: score + explanation + confidence, per
    food, for a given nutrition context."""
    food_id: UUID
    food_name: str
    score: float
    reasons: list[RecommendationReason]
    confidence: ConfidenceBreakdown
