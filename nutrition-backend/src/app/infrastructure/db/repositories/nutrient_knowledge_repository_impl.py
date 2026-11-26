from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.nutrient_knowledge_repository import (
    BioavailabilityRepository,
    NutrientSymptomRepository,
    ScientificReferenceRepository,
)
from app.infrastructure.db.models.nutrient_knowledge import (
    BioavailabilityProfile,
    DeficiencySymptom,
    ExcessSymptom,
    NutrientReference,
    ScientificReference,
)


class SqlAlchemyNutrientSymptomRepository(NutrientSymptomRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_deficiency_symptoms(self, nutrient_id: UUID) -> list[DeficiencySymptom]:
        stmt = select(DeficiencySymptom).where(DeficiencySymptom.nutrient_id == nutrient_id)
        return list(self._session.execute(stmt).scalars().all())

    def get_excess_symptoms(self, nutrient_id: UUID) -> list[ExcessSymptom]:
        stmt = select(ExcessSymptom).where(ExcessSymptom.nutrient_id == nutrient_id)
        return list(self._session.execute(stmt).scalars().all())

    def add_deficiency_symptom(self, symptom: DeficiencySymptom) -> DeficiencySymptom:
        self._session.add(symptom)
        self._session.flush()
        return symptom

    def add_excess_symptom(self, symptom: ExcessSymptom) -> ExcessSymptom:
        self._session.add(symptom)
        self._session.flush()
        return symptom


class SqlAlchemyBioavailabilityRepository(BioavailabilityRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_profiles_for_nutrient(self, nutrient_id: UUID) -> list[BioavailabilityProfile]:
        stmt = select(BioavailabilityProfile).where(BioavailabilityProfile.nutrient_id == nutrient_id)
        return list(self._session.execute(stmt).scalars().all())

    def get_best_match(
        self, nutrient_id: UUID, food_category_id: UUID | None
    ) -> BioavailabilityProfile | None:
        if food_category_id is not None:
            specific_stmt = select(BioavailabilityProfile).where(
                BioavailabilityProfile.nutrient_id == nutrient_id,
                BioavailabilityProfile.food_category_id == food_category_id,
            )
            specific = self._session.execute(specific_stmt).scalars().first()
            if specific is not None:
                return specific

        general_stmt = select(BioavailabilityProfile).where(
            BioavailabilityProfile.nutrient_id == nutrient_id,
            BioavailabilityProfile.food_category_id.is_(None),
        )
        return self._session.execute(general_stmt).scalars().first()


class SqlAlchemyScientificReferenceRepository(ScientificReferenceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_references_for_nutrient(self, nutrient_id: UUID) -> list[ScientificReference]:
        stmt = (
            select(ScientificReference)
            .join(NutrientReference, NutrientReference.reference_id == ScientificReference.id)
            .where(NutrientReference.nutrient_id == nutrient_id)
        )
        return list(self._session.execute(stmt).scalars().all())
