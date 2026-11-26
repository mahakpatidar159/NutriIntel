from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.reference_data_repository import (
    BiomarkerRepository,
    RDARepository,
    UpperLimitRepository,
)
from app.infrastructure.db.models.biomarker import (
    BloodBiomarker,
    RecommendedDailyAllowance,
    ReferenceRange,
    UpperLimit,
)


class SqlAlchemyBiomarkerRepository(BiomarkerRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, biomarker_id: UUID) -> BloodBiomarker | None:
        return self._session.get(BloodBiomarker, biomarker_id)

    def get_by_name(self, name: str) -> BloodBiomarker | None:
        stmt = select(BloodBiomarker).where(BloodBiomarker.name == name)
        return self._session.execute(stmt).scalar_one_or_none()

    def list_all(self) -> list[BloodBiomarker]:
        stmt = select(BloodBiomarker).order_by(BloodBiomarker.name)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, biomarker: BloodBiomarker) -> BloodBiomarker:
        self._session.add(biomarker)
        self._session.flush()
        return biomarker

    def get_reference_range(
        self, biomarker_id: UUID, gender: str, age_years: int
    ) -> ReferenceRange | None:
        stmt = select(ReferenceRange).where(
            ReferenceRange.biomarker_id == biomarker_id,
            ReferenceRange.gender.in_([gender, "any"]),
            ReferenceRange.age_min_years <= age_years,
            ReferenceRange.age_max_years >= age_years,
        )
        return self._session.execute(stmt).scalars().first()

    def add_reference_range(self, reference_range: ReferenceRange) -> ReferenceRange:
        self._session.add(reference_range)
        self._session.flush()
        return reference_range


class SqlAlchemyRDARepository(RDARepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_for_nutrient(
        self, nutrient_id: UUID, gender: str, age_years: int, life_stage: str | None = None
    ) -> RecommendedDailyAllowance | None:
        stmt = select(RecommendedDailyAllowance).where(
            RecommendedDailyAllowance.nutrient_id == nutrient_id,
            RecommendedDailyAllowance.gender.in_([gender, "any"]),
            RecommendedDailyAllowance.age_min_years <= age_years,
            RecommendedDailyAllowance.age_max_years >= age_years,
        )
        if life_stage:
            stmt = stmt.where(RecommendedDailyAllowance.life_stage == life_stage)
        return self._session.execute(stmt).scalars().first()

    def add(self, rda: RecommendedDailyAllowance) -> RecommendedDailyAllowance:
        self._session.add(rda)
        self._session.flush()
        return rda


class SqlAlchemyUpperLimitRepository(UpperLimitRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_for_nutrient(self, nutrient_id: UUID, gender: str, age_years: int) -> UpperLimit | None:
        stmt = select(UpperLimit).where(
            UpperLimit.nutrient_id == nutrient_id,
            UpperLimit.gender.in_([gender, "any"]),
            UpperLimit.age_min_years <= age_years,
            UpperLimit.age_max_years >= age_years,
        )
        return self._session.execute(stmt).scalars().first()

    def add(self, upper_limit: UpperLimit) -> UpperLimit:
        self._session.add(upper_limit)
        self._session.flush()
        return upper_limit
