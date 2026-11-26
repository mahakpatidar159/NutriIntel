"""
CSV/Excel row schemas for the 10 Scientific Knowledge Base datasets.

Each class is both the ETL import format specification (its field
names/types ARE the expected column headers) and the executable
validation ruleset for that dataset — a row that fails to construct
one of these is rejected before touching the database, with a
specific error message pointing at the offending field.

All natural-key fields (biomarker_name, nutrient_name, food_name, ...)
are strings, not UUIDs — CSV sources reference entities by name; the
loader (generic_csv_loader.py) resolves each name to an existing
row's UUID via the relevant repository and fails the row if the name
doesn't resolve. This keeps source files human-authorable/-auditable
without needing to know internal IDs.
"""
from datetime import date

from pydantic import BaseModel, Field, field_validator, model_validator

# --- Shared enums (mirror the DB-level Enum types exactly) ---
GENDER_SCOPE = ("male", "female", "any")
MAPPING_DIRECTION = ("low_indicates_deficiency", "high_indicates_excess", "bidirectional")
SERVING_UNIT_TYPE = ("household_measure", "metric", "count")
FOOD_INTERACTION_TYPE = ("synergistic", "antagonistic", "neutral_caution")
CLINICAL_SEVERITY = ("contraindicated", "serious", "moderate", "minor")
SYMPTOM_SEVERITY = ("mild", "moderate", "severe")
NUTRIENT_RULE_TYPE = ("limit", "increase", "avoid", "monitor")
FOOD_RULE_TYPE = ("avoid", "limit", "encourage")
RULE_SEVERITY = ("critical", "advisory")
ALIAS_TYPE = ("synonym", "regional_name", "scientific_name", "brand_name", "common_misspelling")
# Derived from the ORM model so the validator can never drift from the
# Postgres enum again (they were two hand-maintained copies before).
from app.infrastructure.db.models.knowledge_registry import DATASET_NAME  # noqa: E402


# ---------------------------------------------------------------------------
# 0. Biomarker Catalog (prerequisite for #1 and #2 — identity only, no clinical values)
# ---------------------------------------------------------------------------
class BiomarkerCatalogRow(BaseModel):
    biomarker_name: str = Field(min_length=1, max_length=150)
    unit: str = Field(min_length=1, max_length=20)
    panel: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    related_nutrient_name: str | None = None


# ---------------------------------------------------------------------------
# 1. Biomarker Reference Ranges
# ---------------------------------------------------------------------------
class ReferenceRangeRow(BaseModel):
    biomarker_name: str = Field(min_length=1)
    gender: str
    age_min_years: int = Field(ge=0, le=130)
    age_max_years: int = Field(ge=0, le=130)
    low_threshold: float
    high_threshold: float
    severely_low_threshold: float | None = None
    unit: str = Field(min_length=1)
    source: str = Field(min_length=1, max_length=50)

    @field_validator("gender")
    @classmethod
    def check_gender(cls, v: str) -> str:
        if v not in GENDER_SCOPE:
            raise ValueError(f"gender must be one of {GENDER_SCOPE}, got '{v}'")
        return v

    @model_validator(mode="after")
    def check_ranges(self) -> "ReferenceRangeRow":
        if self.age_min_years > self.age_max_years:
            raise ValueError("age_min_years must be <= age_max_years")
        if self.low_threshold >= self.high_threshold:
            raise ValueError("low_threshold must be < high_threshold")
        if self.severely_low_threshold is not None and self.severely_low_threshold >= self.low_threshold:
            raise ValueError("severely_low_threshold must be < low_threshold")
        return self


# ---------------------------------------------------------------------------
# 2. Biomarker -> Nutrient Mapping
# ---------------------------------------------------------------------------
class BiomarkerNutrientMappingRow(BaseModel):
    biomarker_name: str = Field(min_length=1)
    nutrient_name: str = Field(min_length=1)
    direction: str
    inference_strength: float = Field(ge=0.0, le=1.0)
    rationale: str | None = None
    source: str = Field(min_length=1, max_length=50)

    @field_validator("direction")
    @classmethod
    def check_direction(cls, v: str) -> str:
        if v not in MAPPING_DIRECTION:
            raise ValueError(f"direction must be one of {MAPPING_DIRECTION}, got '{v}'")
        return v


# ---------------------------------------------------------------------------
# 3. Serving Size Database
# ---------------------------------------------------------------------------
class ServingSizeRow(BaseModel):
    food_name: str = Field(min_length=1)
    description: str = Field(min_length=1, max_length=150)
    unit_type: str
    gram_weight: float = Field(gt=0)
    is_default: bool = False
    source: str = Field(min_length=1, max_length=50)

    @field_validator("unit_type")
    @classmethod
    def check_unit_type(cls, v: str) -> str:
        if v not in SERVING_UNIT_TYPE:
            raise ValueError(f"unit_type must be one of {SERVING_UNIT_TYPE}, got '{v}'")
        return v


# ---------------------------------------------------------------------------
# 4. Food Interactions
# ---------------------------------------------------------------------------
class FoodInteractionRow(BaseModel):
    food_name: str = Field(min_length=1)
    interacting_food_name: str | None = None
    interacting_substance_name: str | None = None
    interaction_type: str
    mechanism: str | None = None
    effect_description: str = Field(min_length=1)
    net_effect_percent: float | None = Field(default=None, ge=-100, le=500)
    source: str = Field(min_length=1, max_length=50)

    @field_validator("interaction_type")
    @classmethod
    def check_type(cls, v: str) -> str:
        if v not in FOOD_INTERACTION_TYPE:
            raise ValueError(f"interaction_type must be one of {FOOD_INTERACTION_TYPE}, got '{v}'")
        return v

    @model_validator(mode="after")
    def check_exactly_one_target(self) -> "FoodInteractionRow":
        has_food = bool(self.interacting_food_name)
        has_substance = bool(self.interacting_substance_name)
        if has_food == has_substance:
            raise ValueError(
                "exactly one of interacting_food_name / interacting_substance_name must be set"
            )
        if has_food and self.interacting_food_name.strip().lower() == self.food_name.strip().lower():
            raise ValueError("interacting_food_name must differ from food_name")
        return self


# ---------------------------------------------------------------------------
# 5. Drug-Food Interactions
# ---------------------------------------------------------------------------
class DrugFoodInteractionRow(BaseModel):
    drug_name: str = Field(min_length=1)
    nutrient_name: str | None = None
    food_name: str | None = None
    food_category_name: str | None = None
    severity: str
    mechanism: str | None = None
    effect_description: str = Field(min_length=1)
    clinical_recommendation: str | None = None
    source: str = Field(min_length=1, max_length=50)

    @field_validator("severity")
    @classmethod
    def check_severity(cls, v: str) -> str:
        if v not in CLINICAL_SEVERITY:
            raise ValueError(f"severity must be one of {CLINICAL_SEVERITY}, got '{v}'")
        return v

    @model_validator(mode="after")
    def check_exactly_one_target(self) -> "DrugFoodInteractionRow":
        targets = [self.nutrient_name, self.food_name, self.food_category_name]
        if sum(bool(t) for t in targets) != 1:
            raise ValueError("exactly one of nutrient_name / food_name / food_category_name must be set")
        return self


# ---------------------------------------------------------------------------
# 6 & 7. Deficiency Symptoms / Toxicity (Excess) Symptoms — same shape
# ---------------------------------------------------------------------------
class SymptomRow(BaseModel):
    nutrient_name: str = Field(min_length=1)
    symptom: str = Field(min_length=1, max_length=500)
    severity: str
    description: str | None = None
    source: str = Field(min_length=1, max_length=50)

    @field_validator("severity")
    @classmethod
    def check_severity(cls, v: str) -> str:
        if v not in SYMPTOM_SEVERITY:
            raise ValueError(f"severity must be one of {SYMPTOM_SEVERITY}, got '{v}'")
        return v


# ---------------------------------------------------------------------------
# 8. Disease-specific Nutrition Rules (two row shapes, one condition catalog)
# ---------------------------------------------------------------------------
class ConditionNutrientRuleRow(BaseModel):
    condition_name: str = Field(min_length=1)
    icd10_code: str | None = Field(default=None, max_length=10)
    nutrient_name: str = Field(min_length=1)
    rule_type: str
    max_amount: float | None = Field(default=None, ge=0)
    min_amount: float | None = Field(default=None, ge=0)
    unit: str | None = None
    severity: str
    rationale: str = Field(min_length=1)
    source: str = Field(min_length=1, max_length=50)

    @field_validator("rule_type")
    @classmethod
    def check_rule_type(cls, v: str) -> str:
        if v not in NUTRIENT_RULE_TYPE:
            raise ValueError(f"rule_type must be one of {NUTRIENT_RULE_TYPE}, got '{v}'")
        return v

    @field_validator("severity")
    @classmethod
    def check_severity(cls, v: str) -> str:
        if v not in RULE_SEVERITY:
            raise ValueError(f"severity must be one of {RULE_SEVERITY}, got '{v}'")
        return v

    @model_validator(mode="after")
    def check_amounts_match_rule_type(self) -> "ConditionNutrientRuleRow":
        if self.rule_type in ("limit", "avoid") and self.max_amount is None:
            raise ValueError(f"rule_type='{self.rule_type}' requires max_amount")
        if self.rule_type == "increase" and self.min_amount is None:
            raise ValueError("rule_type='increase' requires min_amount")
        if self.max_amount is not None and self.min_amount is not None and self.min_amount > self.max_amount:
            raise ValueError("min_amount must be <= max_amount")
        if (self.max_amount is not None or self.min_amount is not None) and not self.unit:
            raise ValueError("unit is required when max_amount or min_amount is set")
        return self


class ConditionFoodRuleRow(BaseModel):
    condition_name: str = Field(min_length=1)
    icd10_code: str | None = Field(default=None, max_length=10)
    food_name: str | None = None
    food_category_name: str | None = None
    rule_type: str
    severity: str
    rationale: str = Field(min_length=1)
    source: str = Field(min_length=1, max_length=50)

    @field_validator("rule_type")
    @classmethod
    def check_rule_type(cls, v: str) -> str:
        if v not in FOOD_RULE_TYPE:
            raise ValueError(f"rule_type must be one of {FOOD_RULE_TYPE}, got '{v}'")
        return v

    @field_validator("severity")
    @classmethod
    def check_severity(cls, v: str) -> str:
        if v not in RULE_SEVERITY:
            raise ValueError(f"severity must be one of {RULE_SEVERITY}, got '{v}'")
        return v

    @model_validator(mode="after")
    def check_exactly_one_target(self) -> "ConditionFoodRuleRow":
        if bool(self.food_name) == bool(self.food_category_name):
            raise ValueError("exactly one of food_name / food_category_name must be set")
        return self


# ---------------------------------------------------------------------------
# 9. Food Aliases
# ---------------------------------------------------------------------------
class FoodAliasRow(BaseModel):
    food_name: str = Field(min_length=1)
    alias_name: str = Field(min_length=1, max_length=255)
    alias_type: str
    language_code: str | None = Field(default=None, min_length=2, max_length=2)
    region_code: str | None = Field(default=None, min_length=2, max_length=2)
    source: str = Field(min_length=1, max_length=50)

    @field_validator("alias_type")
    @classmethod
    def check_alias_type(cls, v: str) -> str:
        if v not in ALIAS_TYPE:
            raise ValueError(f"alias_type must be one of {ALIAS_TYPE}, got '{v}'")
        return v

    @model_validator(mode="after")
    def check_alias_differs_from_name(self) -> "FoodAliasRow":
        if self.alias_name.strip().lower() == self.food_name.strip().lower():
            raise ValueError("alias_name must differ from food_name")
        return self


# ---------------------------------------------------------------------------
# Nutrient Catalog (prerequisite seeding — not one of the original 10
# knowledge-base datasets, but every dataset above resolves nutrient
# names against this catalog, so it needs its own importer too).
# ---------------------------------------------------------------------------
class NutrientCatalogRow(BaseModel):
    nutrient_name: str = Field(min_length=1, max_length=150)
    unit: str = Field(min_length=1, max_length=20)
    nutrient_type: str | None = None  # inferred if omitted — see importer
    description: str | None = None

    @field_validator("nutrient_type")
    @classmethod
    def check_nutrient_type(cls, v: str | None) -> str | None:
        if v is not None and v not in ("macronutrient", "vitamin", "mineral", "trace_element", "other"):
            raise ValueError(
                "nutrient_type must be one of macronutrient/vitamin/mineral/trace_element/other"
            )
        return v


# ---------------------------------------------------------------------------
# 10. Knowledge Registry
# ---------------------------------------------------------------------------
class KnowledgeSourceRow(BaseModel):
    dataset_name: str
    publisher: str = Field(min_length=1, max_length=200)
    version_label: str = Field(min_length=1, max_length=100)
    source_url: str | None = Field(default=None, max_length=500)
    license: str | None = Field(default=None, max_length=200)
    retrieved_date: date | None = None
    checksum: str | None = Field(default=None, max_length=128)
    notes: str | None = None

    @field_validator("dataset_name")
    @classmethod
    def check_dataset_name(cls, v: str) -> str:
        if v not in DATASET_NAME:
            raise ValueError(f"dataset_name must be one of {DATASET_NAME}, got '{v}'")
        return v
