"""
Task 3: Nutrient Knowledge Base — assembles the full profile of a
nutrient from several repositories. This service intentionally does
NOT introduce a new "knowledge base" table that duplicates RDA/UL
(already in biomarker.py) or food-source amounts (already in
food_nutrients) — it composes existing + new repositories into one
read model, keeping each fact in exactly one place in the schema.
"""
from uuid import UUID

from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.nutrient_knowledge_repository import (
    BioavailabilityRepository,
    NutrientSymptomRepository,
    ScientificReferenceRepository,
)
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.reference_data_repository import RDARepository, UpperLimitRepository
from app.infrastructure.db.models.nutrient import FoodNutrient
from app.services.nutrition_intelligence.dto import (
    BioavailabilityDTO,
    FoodSourceDTO,
    NutrientProfileDTO,
    ReferenceDTO,
    SymptomDTO,
)


class NutrientNotFoundError(Exception):
    pass


class NutrientKnowledgeService:
    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        rda_repo: RDARepository,
        ul_repo: UpperLimitRepository,
        symptom_repo: NutrientSymptomRepository,
        bioavailability_repo: BioavailabilityRepository,
        reference_repo: ScientificReferenceRepository,
        food_repo: FoodRepository,
        top_food_source_finder: "TopFoodSourceFinder",
    ) -> None:
        self._nutrient_repo = nutrient_repo
        self._rda_repo = rda_repo
        self._ul_repo = ul_repo
        self._symptom_repo = symptom_repo
        self._bioavailability_repo = bioavailability_repo
        self._reference_repo = reference_repo
        self._food_repo = food_repo
        self._top_food_source_finder = top_food_source_finder

    def get_profile(
        self, nutrient_id: UUID, gender: str, age_years: int, top_food_sources_limit: int = 10
    ) -> NutrientProfileDTO:
        nutrient = self._nutrient_repo.get_by_id(nutrient_id)
        if nutrient is None:
            raise NutrientNotFoundError(f"Nutrient {nutrient_id} not found")

        rda = self._rda_repo.get_for_nutrient(nutrient_id, gender, age_years)
        ul = self._ul_repo.get_for_nutrient(nutrient_id, gender, age_years)

        deficiency = [
            SymptomDTO.model_validate(s) for s in self._symptom_repo.get_deficiency_symptoms(nutrient_id)
        ]
        excess = [SymptomDTO.model_validate(s) for s in self._symptom_repo.get_excess_symptoms(nutrient_id)]
        bioavailability = [
            BioavailabilityDTO.model_validate(b)
            for b in self._bioavailability_repo.get_profiles_for_nutrient(nutrient_id)
        ]
        references = [
            ReferenceDTO.model_validate(r) for r in self._reference_repo.get_references_for_nutrient(nutrient_id)
        ]
        top_sources = self._top_food_source_finder.find(nutrient_id, limit=top_food_sources_limit)

        return NutrientProfileDTO(
            nutrient_id=nutrient.id,
            nutrient_name=nutrient.name,
            unit=nutrient.unit,
            nutrient_type=nutrient.nutrient_type,
            rda_amount=float(rda.amount) if rda else None,
            rda_unit=rda.unit if rda else None,
            upper_limit_amount=float(ul.amount) if ul else None,
            upper_limit_unit=ul.unit if ul else None,
            deficiency_symptoms=deficiency,
            excess_symptoms=excess,
            bioavailability_profiles=bioavailability,
            top_food_sources=top_sources,
            references=references,
        )


class TopFoodSourceFinder:
    """
    Separated into its own class (Single Responsibility) because
    "which foods are the best source of nutrient X" is a distinct
    query concern (sorting/ranking food_nutrients) from assembling
    the rest of the knowledge-base profile, and is reused later by
    the Food Ranking Engine's candidate-fetch step.
    """

    def __init__(self, food_nutrient_lookup: "FoodNutrientLookup") -> None:
        self._lookup = food_nutrient_lookup

    def find(self, nutrient_id: UUID, limit: int = 10) -> list[FoodSourceDTO]:
        rows = self._lookup.top_foods_for_nutrient(nutrient_id, limit=limit)
        return [
            FoodSourceDTO(
                food_id=row.food_id,
                food_name=row.food.name,
                amount_per_100g=float(row.amount_per_100g),
                unit=row.nutrient.unit,
            )
            for row in rows
        ]


class FoodNutrientLookup:
    """Small query-only port so TopFoodSourceFinder doesn't depend on
    a full FoodNutrientRepository's write surface — see
    infrastructure/db/repositories for the SQLAlchemy implementation."""

    def top_foods_for_nutrient(self, nutrient_id: UUID, limit: int = 10) -> list[FoodNutrient]:
        raise NotImplementedError
