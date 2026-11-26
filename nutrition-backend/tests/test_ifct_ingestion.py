"""
Tests for the IFCT (Indian Food Composition Table) Extractor,
Transformer, and full importer, plus the FoodCategoryRepository
wiring fix in RepositoryBackedLoader (previously silently dropped
`category_name` for every food ever imported, including USDA).

Uses a small synthetic workbook shaped like the real "Master
Database" sheet (Food Code / Food Name / Food Group / nutrient
columns) — not the real proprietary data, only its structural shape.
"""
import uuid

import openpyxl
import pytest

from app.domain.repositories.food_category_repository import FoodCategoryRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.nutrient_repository import FoodNutrientRepository, NutrientRepository
from app.infrastructure.db.models.food import Food, FoodCategory
from app.infrastructure.db.models.nutrient import FoodNutrient, Nutrient
from app.infrastructure.ingestion.ifct.extractor import IfctExcelExtractor
from app.infrastructure.ingestion.ifct.importer import IfctImporter
from app.infrastructure.ingestion.ifct.transformer import IfctTransformer
from app.infrastructure.ingestion.loader import RepositoryBackedLoader


def _write_master_database(path, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Database"
    ws.append(["Food Code", "Food Name", "Food Group", "Iron", "Vitamin C"])
    for row in rows:
        ws.append(row)
    wb.save(path)


# --- IfctExcelExtractor ---

def test_ifct_extractor_reads_rows_and_builds_nutrient_list(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(path, [["A001", "Spinach, raw", "Green Leafy Vegetables", 2.71, 28.1]])

    records = list(IfctExcelExtractor().extract(str(path)))
    assert len(records) == 1
    assert records[0].source == "ifct"
    assert records[0].source_ref_id == "A001"
    assert records[0].payload["food_name"] == "Spinach, raw"
    assert records[0].payload["food_group"] == "Green Leafy Vegetables"
    nutrient_names = {n["name"] for n in records[0].payload["nutrients"]}
    assert nutrient_names == {"Iron", "Vitamin C"}


def test_ifct_extractor_skips_rows_missing_food_code_or_name(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(
        path,
        [
            ["A001", "Spinach, raw", "Green Leafy Vegetables", 2.71, 28.1],
            [None, "Missing Code", "Vegetables", 1.0, 1.0],
            ["A002", None, "Vegetables", 1.0, 1.0],
        ],
    )
    records = list(IfctExcelExtractor().extract(str(path)))
    assert len(records) == 1
    assert records[0].source_ref_id == "A001"


def test_ifct_extractor_skips_non_numeric_nutrient_cells_without_failing_the_row(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(path, [["A001", "Spinach, raw", "Green Leafy Vegetables", "n/a", 28.1]])
    records = list(IfctExcelExtractor().extract(str(path)))
    assert len(records) == 1
    nutrient_names = {n["name"] for n in records[0].payload["nutrients"]}
    assert nutrient_names == {"Vitamin C"}  # Iron's "n/a" cell dropped, not fatal


def test_ifct_extractor_raises_on_missing_sheet(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(path, [])
    with pytest.raises(ValueError, match="not found"):
        list(IfctExcelExtractor(sheet_name="Does Not Exist").extract(str(path)))  # generator: raises on iteration


# --- IfctTransformer ---

def test_ifct_transformer_maps_raw_record_to_canonical_shape(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(path, [["A001", "Spinach, raw", "Green Leafy Vegetables", 2.71, 28.1]])
    raw = next(IfctExcelExtractor().extract(str(path)))

    canonical = IfctTransformer().transform(raw)
    assert canonical.name == "Spinach, raw"
    assert canonical.category_name == "Green Leafy Vegetables"
    assert canonical.serving_sizes == []
    assert {n.nutrient_name for n in canonical.nutrients} == {"Iron", "Vitamin C"}
    iron = next(n for n in canonical.nutrients if n.nutrient_name == "Iron")
    assert iron.amount_per_100g == pytest.approx(2.71)


# --- Fakes for the full pipeline / RepositoryBackedLoader test ---

class FakeFoodRepo(FoodRepository):
    def __init__(self):
        self._by_ref = {}
        self.added = []

    def get_by_id(self, food_id):
        return next((f for f in self._by_ref.values() if f.id == food_id), None)

    def get_by_source_ref(self, source, source_ref_id):
        return self._by_ref.get((source, source_ref_id))

    def get_by_name(self, name):
        return next((f for f in self._by_ref.values() if f.name == name), None)

    def search_by_name(self, query, limit=20, offset=0):
        return []

    def list_by_category(self, category_id, limit=20, offset=0):
        return []

    def add(self, food):
        food.id = uuid.uuid4()
        food.serving_sizes = []
        self._by_ref[(food.source, food.source_ref_id)] = food
        self.added.append(food)
        return food

    def update(self, food):
        return food

    def delete(self, food_id):
        return None


class FakeNutrientRepo(NutrientRepository):
    def __init__(self, names):
        self._by_name = {n: Nutrient(name=n, unit="mg", nutrient_type="other") for n in names}
        for n in self._by_name.values():
            n.id = uuid.uuid4()

    def get_by_id(self, nutrient_id):
        return next((n for n in self._by_name.values() if n.id == nutrient_id), None)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self, limit=100, offset=0):
        return list(self._by_name.values())

    def add(self, nutrient):
        return nutrient


class FakeFoodNutrientRepo(FoodNutrientRepository):
    def __init__(self):
        self.saved = []

    def upsert(self, food_nutrient):
        self.saved.append(food_nutrient)
        return food_nutrient

    def list_for_food(self, food_id):
        return [fn for fn in self.saved if fn.food_id == food_id]


class FakeFoodCategoryRepo(FoodCategoryRepository):
    def __init__(self):
        self._by_name = {}
        self.created = []

    def get_by_name(self, name):
        return self._by_name.get(name)

    def get_by_id(self, category_id):
        return next((c for c in self._by_name.values() if c.id == category_id), None)

    def add(self, category):
        category.id = uuid.uuid4()
        self._by_name[category.name] = category
        return category

    def get_or_create(self, name):
        existing = self.get_by_name(name)
        if existing is not None:
            return existing
        created = self.add(FoodCategory(name=name.strip()))
        self.created.append(created)
        return created


def test_ifct_importer_full_pipeline_persists_food_category_and_nutrients(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(
        path,
        [
            ["A001", "Spinach, raw", "Green Leafy Vegetables", 2.71, 28.1],
            ["A002", "Amaranth leaves", "Green Leafy Vegetables", 1.5, 10.0],
        ],
    )
    food_repo = FakeFoodRepo()
    nutrient_repo = FakeNutrientRepo(["Iron", "Vitamin C"])
    food_nutrient_repo = FakeFoodNutrientRepo()
    category_repo = FakeFoodCategoryRepo()
    loader = RepositoryBackedLoader(food_repo, nutrient_repo, food_nutrient_repo, category_repo)

    importer = IfctImporter(loader)
    summary = importer.run(str(path))

    assert summary.records_extracted == 2
    assert summary.records_loaded == 2
    assert summary.records_failed == 0
    assert len(food_repo.added) == 2
    assert len(food_nutrient_repo.saved) == 4  # 2 foods x 2 nutrients each

    # Regression test for the pre-existing category-dropping bug: both
    # foods share one category (get_or_create -> reused, not duplicated).
    assert len(category_repo.created) == 1
    assert all(f.category_id == category_repo.created[0].id for f in food_repo.added)


def test_repository_backed_loader_skips_category_assignment_when_repo_not_wired(tmp_path):
    """Backward compatibility: category_repo is optional. Without it,
    loading should still succeed (just without a category_id) rather
    than raising — matching the pre-fix behavior for callers that
    haven't wired FoodCategoryRepository yet."""
    path = tmp_path / "ifct.xlsx"
    _write_master_database(path, [["A001", "Spinach, raw", "Green Leafy Vegetables", 2.71, 28.1]])

    food_repo = FakeFoodRepo()
    nutrient_repo = FakeNutrientRepo(["Iron", "Vitamin C"])
    food_nutrient_repo = FakeFoodNutrientRepo()
    loader = RepositoryBackedLoader(food_repo, nutrient_repo, food_nutrient_repo)  # no category_repo

    importer = IfctImporter(loader)
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert food_repo.added[0].category_id is None


def test_ifct_importer_reports_unknown_nutrient_without_failing_the_food(tmp_path):
    path = tmp_path / "ifct.xlsx"
    _write_master_database(path, [["A001", "Spinach, raw", "Green Leafy Vegetables", 2.71, 28.1]])

    food_repo = FakeFoodRepo()
    nutrient_repo = FakeNutrientRepo(["Iron"])  # "Vitamin C" missing from catalog
    food_nutrient_repo = FakeFoodNutrientRepo()
    category_repo = FakeFoodCategoryRepo()
    loader = RepositoryBackedLoader(food_repo, nutrient_repo, food_nutrient_repo, category_repo)

    importer = IfctImporter(loader)
    summary = importer.run(str(path))

    assert summary.records_loaded == 1  # the food itself still loads
    assert len(food_nutrient_repo.saved) == 1  # only Iron persisted, Vitamin C silently skipped by design
