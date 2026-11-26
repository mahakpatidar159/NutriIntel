"""
Tests for CandidateAssembler (services/nutrition_intelligence/candidate_assembler.py).

This module had no test coverage at all before this session, despite
sitting directly upstream of every ranking call — this closes that
gap. In-memory fakes only, per this project's established pattern.

STATIC VERIFICATION ONLY — see HANDOFF.md §8. Never executed in this
sandbox (no pydantic/sqlalchemy available); verified via py_compile,
manual signature tracing against the domain repository ABCs and the
Food/FoodNutrient/DietaryTag ORM models, and the AST-based
undefined-name / ABC-completeness scripts described in HANDOFF.md.
"""
import uuid

from app.domain.repositories.dietary_tag_repository import DietaryTagRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.nutrient_repository import FoodNutrientRepository
from app.services.nutrition_intelligence.candidate_assembler import CandidateAssembler


class _Food:
    def __init__(self, id_, name, category_id=None):
        self.id = id_
        self.name = name
        self.category_id = category_id


class _FoodNutrientLink:
    def __init__(self, nutrient_id, amount_per_100g):
        self.nutrient_id = nutrient_id
        self.amount_per_100g = amount_per_100g


class _Tag:
    def __init__(self, name, category):
        self.name = name
        self.category = category


class _FoodDietaryTag:
    def __init__(self, tag_name, tag_category, presence):
        self.tag = _Tag(tag_name, tag_category)
        self.presence = presence


class FakeFoodRepo(FoodRepository):
    def __init__(self, foods, by_category=None):
        self._by_id = {f.id: f for f in foods}
        self._by_category = by_category or {}

    def get_by_id(self, food_id):
        return self._by_id.get(food_id)

    def get_by_source_ref(self, source, source_ref_id):
        return None

    def get_by_name(self, name):
        return next((f for f in self._by_id.values() if f.name == name), None)

    def search_by_name(self, query, limit=20, offset=0):
        return []

    def list_by_category(self, category_id, limit=20, offset=0):
        return self._by_category.get(category_id, [])[:limit]

    def add(self, food):
        return food

    def update(self, food):
        return food

    def delete(self, food_id):
        return None


class FakeFoodNutrientRepo(FoodNutrientRepository):
    def __init__(self, links_by_food):
        self._links_by_food = links_by_food

    def upsert(self, food_nutrient):
        return food_nutrient

    def list_for_food(self, food_id):
        return self._links_by_food.get(food_id, [])


class FakeDietaryTagRepo(DietaryTagRepository):
    def __init__(self, tags_by_food):
        self._tags_by_food = tags_by_food

    def get_tags_for_food(self, food_id):
        return self._tags_by_food.get(food_id, [])

    def get_tags_for_foods(self, food_ids):
        return {fid: self._tags_by_food.get(fid, []) for fid in food_ids}


def test_assemble_by_ids_builds_full_candidate():
    food_id = uuid.uuid4()
    category_id = uuid.uuid4()
    iron_id = uuid.uuid4()

    food_repo = FakeFoodRepo([_Food(food_id, "Spinach", category_id)])
    food_nutrient_repo = FakeFoodNutrientRepo({food_id: [_FoodNutrientLink(iron_id, 2.7)]})
    dietary_tag_repo = FakeDietaryTagRepo(
        {food_id: [_FoodDietaryTag("vegan", "lifestyle", "certified")]}
    )
    assembler = CandidateAssembler(food_repo, food_nutrient_repo, dietary_tag_repo)

    candidates = assembler.assemble_by_ids([food_id])

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.food_id == food_id
    assert candidate.name == "Spinach"
    assert candidate.category_id == category_id
    assert candidate.nutrient_amounts == {iron_id: 2.7}
    assert candidate.dietary_tags[0].name == "vegan"
    assert candidate.dietary_tags[0].category == "lifestyle"
    assert candidate.dietary_tags[0].presence == "certified"


def test_assemble_by_ids_skips_ids_that_dont_resolve_to_a_food():
    """A stale/deleted food_id in the candidate list should be
    silently dropped, not raise or produce a broken candidate."""
    known_id = uuid.uuid4()
    missing_id = uuid.uuid4()
    food_repo = FakeFoodRepo([_Food(known_id, "Lentils")])
    assembler = CandidateAssembler(food_repo, FakeFoodNutrientRepo({}), FakeDietaryTagRepo({}))

    candidates = assembler.assemble_by_ids([known_id, missing_id])

    assert len(candidates) == 1
    assert candidates[0].food_id == known_id


def test_assemble_by_ids_food_with_no_nutrients_or_tags_gets_empty_defaults():
    food_id = uuid.uuid4()
    food_repo = FakeFoodRepo([_Food(food_id, "Water")])
    assembler = CandidateAssembler(food_repo, FakeFoodNutrientRepo({}), FakeDietaryTagRepo({}))

    candidates = assembler.assemble_by_ids([food_id])

    assert candidates[0].nutrient_amounts == {}
    assert candidates[0].dietary_tags == []


def test_assemble_by_category_delegates_to_list_by_category_then_assembles():
    category_id = uuid.uuid4()
    food_a = _Food(uuid.uuid4(), "Apple", category_id)
    food_b = _Food(uuid.uuid4(), "Banana", category_id)
    food_repo = FakeFoodRepo([food_a, food_b], by_category={category_id: [food_a, food_b]})
    assembler = CandidateAssembler(food_repo, FakeFoodNutrientRepo({}), FakeDietaryTagRepo({}))

    candidates = assembler.assemble_by_category(category_id, limit=10)

    assert {c.name for c in candidates} == {"Apple", "Banana"}


def test_assemble_by_category_respects_limit_from_the_repository():
    category_id = uuid.uuid4()
    foods = [_Food(uuid.uuid4(), f"Food {i}", category_id) for i in range(5)]
    food_repo = FakeFoodRepo(foods, by_category={category_id: foods})
    assembler = CandidateAssembler(food_repo, FakeFoodNutrientRepo({}), FakeDietaryTagRepo({}))

    candidates = assembler.assemble_by_category(category_id, limit=2)

    assert len(candidates) == 2
