from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.infrastructure.db.models.biomarker_nutrient_mapping import BiomarkerNutrientMapping


class SqlAlchemyBiomarkerNutrientMappingRepository(BiomarkerNutrientMappingRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_nutrients_for_biomarker(self, biomarker_id: UUID) -> list[BiomarkerNutrientMapping]:
        stmt = select(BiomarkerNutrientMapping).where(
            BiomarkerNutrientMapping.biomarker_id == biomarker_id
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_biomarkers_for_nutrient(self, nutrient_id: UUID) -> list[BiomarkerNutrientMapping]:
        stmt = select(BiomarkerNutrientMapping).where(
            BiomarkerNutrientMapping.nutrient_id == nutrient_id
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, mapping: BiomarkerNutrientMapping) -> BiomarkerNutrientMapping:
        self._session.add(mapping)
        self._session.flush()
        return mapping
