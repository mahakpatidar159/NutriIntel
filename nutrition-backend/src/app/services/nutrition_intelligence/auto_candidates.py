"""
Chooses candidate foods automatically when the caller supplies none.

Before this, the ranking engine only scored a hand-built food list, so the UI
made 'search and add foods' a mandatory first step. Now an empty list means
"choose for me": take the foods richest in each nutrient the person needs
(direction 'increase'), then let the normal pipeline apply the safety
filters (diet type, allergens) and ranking to that pool.

Spices/condiments, sugars and miscellaneous foods are excluded from the pool:
ranked purely on content per 100 g they would dominate (turmeric powder,
mace, cumin and asafoetida topped the iron list in the IFCT data) although
nobody eats them as a source of the nutrient. This is a stop-gap — the
dish-level planner (HANDOFF §6b.4) replaces it.
"""
from typing import Protocol
from uuid import UUID

from app.services.nutrition_intelligence.dto import NutrientPriority

NOT_MEAL_CATEGORIES = frozenset({"Condiments and Spices", "Sugars", "Miscellaneous Foods"})


class TopFoodsLookup(Protocol):
    def top_foods_for_nutrient(self, nutrient_id: UUID, limit: int = 10) -> list: ...


class AutoCandidateSelector:
    def __init__(
        self,
        lookup: TopFoodsLookup,
        per_nutrient: int = 120,
        fetch_limit: int = 600,
        max_total: int = 300,
    ) -> None:
        # per_nutrient is generous on purpose: safety filters run AFTER selection,
        # so a vegetarian must still end up with plenty of candidates.
        self._lookup = lookup
        self._per_nutrient = per_nutrient
        self._fetch_limit = fetch_limit
        self._max_total = max_total

    def select(self, priorities: list[NutrientPriority]) -> list[UUID]:
        chosen: list[UUID] = []
        seen: set[UUID] = set()
        for priority in priorities:
            if priority.direction != "increase":
                continue
            taken = 0
            for row in self._lookup.top_foods_for_nutrient(priority.nutrient_id, limit=self._fetch_limit):
                food = row.food
                category = food.category.name if getattr(food, "category", None) else None
                if category in NOT_MEAL_CATEGORIES or food.id in seen:
                    continue
                seen.add(food.id)
                chosen.append(food.id)
                taken += 1
                if taken >= self._per_nutrient or len(chosen) >= self._max_total:
                    break
        return chosen
