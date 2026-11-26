"""
Importing every model module here ensures Alembic's `target_metadata`
(which points at `Base.metadata`) sees the full schema during
`alembic revision --autogenerate`, regardless of which module the
caller imports first.
"""
from app.infrastructure.db.models.biomarker import (
    BloodBiomarker,
    RecommendedDailyAllowance,
    ReferenceRange,
    UpperLimit,
)
from app.infrastructure.db.models.biomarker_nutrient_mapping import BiomarkerNutrientMapping
from app.infrastructure.db.models.blood_report import BloodReport, BloodReportEntry
from app.infrastructure.db.models.condition_rule import (
    ConditionFoodRule,
    ConditionNutrientRule,
    MedicalCondition,
)
from app.infrastructure.db.models.dietary_tag import DietaryTag, FoodDietaryTag
from app.infrastructure.db.models.drug_food_interaction import DrugFoodInteraction
from app.infrastructure.db.models.food import Food, FoodCategory
from app.infrastructure.db.models.food_alias import FoodAlias
from app.infrastructure.db.models.food_interaction import FoodInteraction
from app.infrastructure.db.models.future import MealPlan, MealPlanItem, ProgressRecord, User
from app.infrastructure.db.models.interaction import NutrientInteraction, Substance
from app.infrastructure.db.models.knowledge_registry import KnowledgeImportBatch, KnowledgeSource
from app.infrastructure.db.models.nutrient import FoodNutrient, Nutrient, ServingSize
from app.infrastructure.db.models.nutrient_knowledge import (
    BioavailabilityProfile,
    DeficiencySymptom,
    ExcessSymptom,
    NutrientReference,
    ScientificReference,
)

__all__ = [
    "Food",
    "FoodCategory",
    "Nutrient",
    "FoodNutrient",
    "ServingSize",
    "BloodBiomarker",
    "ReferenceRange",
    "RecommendedDailyAllowance",
    "UpperLimit",
    "User",
    "MealPlan",
    "MealPlanItem",
    "ProgressRecord",
    # Nutrition Intelligence Layer
    "BiomarkerNutrientMapping",
    "DeficiencySymptom",
    "ExcessSymptom",
    "BioavailabilityProfile",
    "ScientificReference",
    "NutrientReference",
    "Substance",
    "NutrientInteraction",
    "DietaryTag",
    "FoodDietaryTag",
    # Scientific Knowledge Base (datasets 4, 5, 8, 9, 10)
    "FoodInteraction",
    "DrugFoodInteraction",
    "MedicalCondition",
    "ConditionNutrientRule",
    "ConditionFoodRule",
    "FoodAlias",
    "KnowledgeSource",
    "KnowledgeImportBatch",
    # Blood Report Processing (Phase 2)
    "BloodReport",
    "BloodReportEntry",
]
