"""
Task 4: Food Interaction / Drug-Food Interaction service.

Thin query-facing wrapper over InteractionRepository that resolves
the counterpart name (a related nutrient or a substance/drug) into a
display-ready DTO. Kept separate from the ranking engine so the same
interaction data can be surfaced directly via an API endpoint (e.g.
"show me interactions for Iron") independent of any ranking run.
"""
from uuid import UUID

from app.domain.repositories.interaction_repository import InteractionRepository
from app.infrastructure.db.models.interaction import NutrientInteraction
from app.services.nutrition_intelligence.dto import InteractionDTO


class InteractionService:
    def __init__(self, interaction_repo: InteractionRepository) -> None:
        self._interaction_repo = interaction_repo

    def get_interactions_for_nutrient(self, nutrient_id: UUID) -> list[InteractionDTO]:
        interactions = self._interaction_repo.get_interactions_for_nutrient(nutrient_id)
        return [self._to_dto(i, viewed_from=nutrient_id) for i in interactions]

    @staticmethod
    def _to_dto(interaction: NutrientInteraction, viewed_from: UUID) -> InteractionDTO:
        if interaction.related_substance_id is not None:
            counterpart_name = interaction.related_substance.name
        elif interaction.nutrient_id == viewed_from:
            counterpart_name = interaction.related_nutrient.name
        else:
            counterpart_name = interaction.nutrient.name

        return InteractionDTO(
            interaction_type=interaction.interaction_type,
            absorption_modifier_percent=(
                float(interaction.absorption_modifier_percent)
                if interaction.absorption_modifier_percent is not None
                else None
            ),
            effect_description=interaction.effect_description,
            counterpart_name=counterpart_name,
        )
