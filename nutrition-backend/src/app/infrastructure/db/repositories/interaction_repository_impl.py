from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.domain.repositories.interaction_repository import InteractionRepository
from app.infrastructure.db.models.interaction import NutrientInteraction


class SqlAlchemyInteractionRepository(InteractionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_interactions_for_nutrient(self, nutrient_id: UUID) -> list[NutrientInteraction]:
        # Interactions are stored directionally (nutrient_id = the
        # "subject" nutrient) but should be discoverable from either
        # side, so we also match rows where this nutrient appears as
        # the related_nutrient_id.
        stmt = select(NutrientInteraction).where(
            or_(
                NutrientInteraction.nutrient_id == nutrient_id,
                NutrientInteraction.related_nutrient_id == nutrient_id,
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_interaction_between(
        self, nutrient_id: UUID, other_nutrient_id: UUID
    ) -> NutrientInteraction | None:
        stmt = select(NutrientInteraction).where(
            or_(
                (NutrientInteraction.nutrient_id == nutrient_id)
                & (NutrientInteraction.related_nutrient_id == other_nutrient_id),
                (NutrientInteraction.nutrient_id == other_nutrient_id)
                & (NutrientInteraction.related_nutrient_id == nutrient_id),
            )
        )
        return self._session.execute(stmt).scalars().first()

    def add(self, interaction: NutrientInteraction) -> NutrientInteraction:
        self._session.add(interaction)
        self._session.flush()
        return interaction
