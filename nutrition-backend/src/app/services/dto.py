"""
Data Transfer Objects returned by the service layer. Routers depend
on these, never on ORM models directly — this keeps SQLAlchemy
entities from leaking into the API/response schema layer.
"""
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NutrientAmountDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nutrient_id: UUID
    nutrient_name: str
    unit: str
    amount_per_100g: float


class FoodDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    category_id: UUID | None
    source: str
    is_verified: bool


class FoodDetailDTO(FoodDTO):
    nutrients: list[NutrientAmountDTO] = []


class NutrientDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    unit: str
    nutrient_type: str
    description: str | None


class BiomarkerDTO(BaseModel):
    """One entry of the biomarker catalog (public reference data)."""
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    unit: str
    panel: str | None = None
    description: str | None = None


class BiomarkerClassificationDTO(BaseModel):
    """Result of comparing one reported value to its reference range.
    `status` is computed, never hardcoded."""

    biomarker_id: UUID
    biomarker_name: str
    reported_value: float
    unit: str
    low_threshold: float
    high_threshold: float
    status: str  # normal | borderline | low | severely_low | high
