"""FoodService regression tests (added in the runtime audit).

GET /foods/{id} returned 500 for EVERY real food: FoodDetailDTO.model_validate(food)
read the ORM `food.nutrients` relationship (FoodNutrient rows, which have no
`nutrient_name`/`unit`) as NutrientAmountDTO. Earlier fakes had no `.nutrients`
attribute, so nothing exercised that path.
"""
import uuid
from types import SimpleNamespace

import pytest

from app.services.food_service import FoodNotFoundError, FoodService


def _orm_like_food(n_links=2):
    # Mirrors the real ORM object: scalar fields PLUS a `.nutrients` relationship
    # of bare association rows lacking nutrient_name / unit.
    bare_links = [SimpleNamespace(nutrient_id=uuid.uuid4(), amount_per_100g=1.0) for _ in range(n_links)]
    return SimpleNamespace(
        id=uuid.uuid4(), name="Wheat flour, atta", description=None,
        category_id=None, source="ifct", is_verified=True, nutrients=bare_links,
    )


class _FoodRepo:
    def __init__(self, food):
        self._food = food

    def get_by_id(self, food_id):
        return self._food if self._food and self._food.id == food_id else None


class _LinkRepo:
    def __init__(self, links):
        self._links = links

    def list_for_food(self, food_id):
        return self._links


def test_get_food_detail_does_not_choke_on_orm_nutrients_relationship():
    food = _orm_like_food()
    iron = SimpleNamespace(name="Iron", unit="mg")
    links = [SimpleNamespace(nutrient_id=uuid.uuid4(), nutrient=iron, amount_per_100g="4.9")]
    detail = FoodService(_FoodRepo(food), _LinkRepo(links)).get_food_detail(food.id)

    assert detail.name == "Wheat flour, atta"
    assert len(detail.nutrients) == 1
    assert detail.nutrients[0].nutrient_name == "Iron"
    assert detail.nutrients[0].unit == "mg"
    assert detail.nutrients[0].amount_per_100g == pytest.approx(4.9)


def test_get_food_detail_raises_for_unknown_food():
    with pytest.raises(FoodNotFoundError):
        FoodService(_FoodRepo(None), _LinkRepo([])).get_food_detail(uuid.uuid4())
