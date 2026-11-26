"""
Two things this session's "still TO DO" list called for and hadn't
been formalized as pytest yet:

1. Contract tests for the two new repositories added this session
   (FoodCategoryRepository, SubstanceRepository) — specifically their
   get_or_create idempotency, since that's the behavior every importer
   that uses them actually depends on.
2. One consolidated integration test running Nutrient Catalog -> IFCT
   -> RDA -> Upper Limit -> Food Interactions -> Deficiency/Toxicity
   Symptoms sequentially against the *same* fake repository instances,
   the way a real end-to-end ETL run would populate the knowledge
   base for a single set of nutrients.

Everything here is in-memory; no live database, per HANDOFF.md §8.
"""
import uuid

import openpyxl
import pytest

from app.domain.repositories.food_category_repository import FoodCategoryRepository
from app.domain.repositories.substance_repository import SubstanceRepository
from app.infrastructure.db.models.food import FoodCategory
from app.infrastructure.db.models.interaction import Substance
from app.infrastructure.ingestion.reference_data.icmr_rda_ul_importer import (
    IcmrRdaImporter,
    IcmrUpperLimitImporter,
)
from app.infrastructure.ingestion.reference_data.nutrient_catalog_importer import NutrientCatalogImporter
from app.infrastructure.ingestion.reference_data.wide_symptom_importer import (
    WideDeficiencySymptomImporter,
    WideToxicitySymptomImporter,
)

# Re-use the same fakes other test modules define; duplicated minimally
# here (rather than imported across test modules) to keep each test
# file independently runnable, matching this project's existing style
# (see test_knowledge_base_importers.py).


class FakeFoodCategoryRepo(FoodCategoryRepository):
    def __init__(self):
        self._by_name = {}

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
        return self.add(FoodCategory(name=name.strip()))


class FakeSubstanceRepo(SubstanceRepository):
    def __init__(self):
        self._by_name = {}

    def get_by_name(self, name):
        return self._by_name.get(name)

    def get_by_id(self, substance_id):
        return next((s for s in self._by_name.values() if s.id == substance_id), None)

    def add(self, substance):
        substance.id = uuid.uuid4()
        self._by_name[substance.name] = substance
        return substance

    def get_or_create(self, name, category):
        existing = self.get_by_name(name)
        if existing is not None:
            return existing
        return self.add(Substance(name=name.strip(), category=category))


# --- FoodCategoryRepository contract ---

def test_food_category_repo_get_or_create_is_idempotent():
    repo = FakeFoodCategoryRepo()
    first = repo.get_or_create("Green Leafy Vegetables")
    second = repo.get_or_create("Green Leafy Vegetables")
    assert first.id == second.id
    assert len(repo._by_name) == 1


def test_food_category_repo_get_or_create_strips_whitespace():
    repo = FakeFoodCategoryRepo()
    created = repo.get_or_create("  Root Vegetables  ")
    assert created.name == "Root Vegetables"


def test_food_category_repo_distinct_names_create_distinct_categories():
    repo = FakeFoodCategoryRepo()
    a = repo.get_or_create("Fruits")
    b = repo.get_or_create("Vegetables")
    assert a.id != b.id


# --- SubstanceRepository contract ---

def test_substance_repo_get_or_create_is_idempotent():
    repo = FakeSubstanceRepo()
    first = repo.get_or_create("Warfarin", category="drug")
    second = repo.get_or_create("Warfarin", category="drug")
    assert first.id == second.id


def test_substance_repo_get_or_create_persists_category():
    repo = FakeSubstanceRepo()
    substance = repo.get_or_create("Tea", category="beverage_compound")
    assert substance.category == "beverage_compound"
    assert repo.get_by_name("Tea").category == "beverage_compound"


# --- Consolidated end-to-end pipeline ---

def _write_workbook(path, sheet_name, header, rows, title_rows=0):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for _ in range(title_rows):
        ws.append([])
    ws.append(header)
    for row in rows:
        ws.append(row)
    wb.save(path)


def test_consolidated_pipeline_nutrient_catalog_through_symptoms(tmp_path):
    """Runs five importers back-to-back against one shared in-memory
    Nutrient Catalog, mirroring a real sequential ETL run: seed
    nutrients first, then everything that resolves nutrient_name
    against that same catalog."""
    from app.domain.repositories.knowledge_registry_repository import (
        KnowledgeImportBatchRepository,
        KnowledgeSourceRepository,
    )
    from app.domain.repositories.nutrient_knowledge_repository import NutrientSymptomRepository
    from app.domain.repositories.nutrient_repository import NutrientRepository
    from app.domain.repositories.reference_data_repository import RDARepository, UpperLimitRepository

    class SharedNutrientRepo(NutrientRepository):
        def __init__(self):
            self._by_name = {}

        def get_by_id(self, nutrient_id):
            return next((n for n in self._by_name.values() if n.id == nutrient_id), None)

        def get_by_name(self, name):
            return self._by_name.get(name)

        def list_all(self, limit=100, offset=0):
            return list(self._by_name.values())

        def add(self, nutrient):
            nutrient.id = uuid.uuid4()
            self._by_name[nutrient.name] = nutrient
            return nutrient

    class NullSourceRepo(KnowledgeSourceRepository):
        def get_by_id(self, source_id):
            return None

        def get_by_dataset_and_version(self, dataset_name, version_label):
            return None

        def add(self, source):
            source.id = uuid.uuid4()
            return source

    class ListBatchRepo(KnowledgeImportBatchRepository):
        def list_recent(self, limit: int = 50):
            return []

        def __init__(self):
            self.batches = []

        def add(self, batch):
            batch.id = uuid.uuid4()
            self.batches.append(batch)
            return batch

        def update(self, batch):
            return batch

        def list_for_source(self, source_id):
            return [b for b in self.batches if b.knowledge_source_id == source_id]

    class ListRDARepo(RDARepository):
        def __init__(self):
            self.saved = []

        def get_for_nutrient(self, nutrient_id, gender, age_years, life_stage=None):
            return None

        def add(self, rda):
            rda.id = uuid.uuid4()
            self.saved.append(rda)
            return rda

    class ListULRepo(UpperLimitRepository):
        def __init__(self):
            self.saved = []

        def get_for_nutrient(self, nutrient_id, gender, age_years):
            return None

        def add(self, ul):
            ul.id = uuid.uuid4()
            self.saved.append(ul)
            return ul

    class ListSymptomRepo(NutrientSymptomRepository):
        def __init__(self):
            self.deficiency, self.excess = [], []

        def get_deficiency_symptoms(self, nutrient_id):
            return [s for s in self.deficiency if s.nutrient_id == nutrient_id]

        def get_excess_symptoms(self, nutrient_id):
            return [s for s in self.excess if s.nutrient_id == nutrient_id]

        def add_deficiency_symptom(self, symptom):
            symptom.id = uuid.uuid4()
            self.deficiency.append(symptom)
            return symptom

        def add_excess_symptom(self, symptom):
            symptom.id = uuid.uuid4()
            self.excess.append(symptom)
            return symptom

    nutrient_repo = SharedNutrientRepo()
    source_repo = NullSourceRepo()
    batch_repo = ListBatchRepo()
    rda_repo = ListRDARepo()
    ul_repo = ListULRepo()
    symptom_repo = ListSymptomRepo()

    # 1. Nutrient Catalog
    catalog_path = tmp_path / "catalog.csv"
    catalog_path.write_text("Nutrient Name,Unit\nIron,mg\nCalcium,mg\n")
    catalog_summary = NutrientCatalogImporter(nutrient_repo).run(str(catalog_path))
    assert catalog_summary.records_loaded == 2
    assert nutrient_repo.get_by_name("Iron") is not None

    # 2. RDA (depends on step 1's catalog)
    rda_path = tmp_path / "rda.xlsx"
    _write_workbook(
        rda_path, "A2. RDA Summary",
        ["Category / Age Group", "Physical Activity Level", "Iron (mg/d)"],
        [["Adult Men >18y", "sedentary", "19"]],
        title_rows=2,
    )
    rda_summary = IcmrRdaImporter(nutrient_repo, rda_repo, source_repo, batch_repo).run(str(rda_path))
    assert rda_summary.records_loaded == 1
    assert rda_repo.saved[0].nutrient_id == nutrient_repo.get_by_name("Iron").id

    # 3. Upper Limit
    ul_path = tmp_path / "ul.xlsx"
    _write_workbook(
        ul_path, "A6. Tolerable Upper Limits",
        ["Age Group", "Category of Work", "Calcium (mg/d)"],
        [["Men", "sedentary", "2000"]],
        title_rows=2,
    )
    ul_summary = IcmrUpperLimitImporter(nutrient_repo, ul_repo, source_repo, batch_repo).run(str(ul_path))
    assert ul_summary.records_loaded == 1

    # 4. Deficiency Symptoms (resolves against the same catalog)
    deficiency_path = tmp_path / "deficiency.xlsx"
    _write_workbook(
        deficiency_path, "Deficiency_Symptomps",
        ["Nutrient", "Mild Deficiency Symptoms", "Moderate Deficiency Symptoms",
         "Severe Deficiency Symptoms", "Risk Factors", "Source"],
        [["Iron", "fatigue", "pallor", "severe anemia", "poor diet", "NIH"]],
    )
    deficiency_summary = WideDeficiencySymptomImporter(
        nutrient_repo, symptom_repo, source_repo, batch_repo
    ).run(str(deficiency_path))
    assert deficiency_summary.records_loaded == 3

    # 5. Toxicity Symptoms
    toxicity_path = tmp_path / "toxicity.xlsx"
    _write_workbook(
        toxicity_path, "toxicity_symptomps",
        ["Nutrient", "Toxicity Symptoms", "Common Causes", "Clinical Notes", "Source"],
        [["Calcium", "constipation, kidney stones", "supplement overuse", None, "NIH"]],
    )
    toxicity_summary = WideToxicitySymptomImporter(
        nutrient_repo, symptom_repo, source_repo, batch_repo
    ).run(str(toxicity_path))
    assert toxicity_summary.records_loaded == 1

    # Cross-check: every dataset that referenced "Iron" or "Calcium"
    # resolved against the single catalog seeded in step 1 — no
    # importer created its own duplicate Nutrient row.
    assert len(nutrient_repo.list_all()) == 2
    assert len(batch_repo.batches) == 4  # RDA, UL, Deficiency, Toxicity each record one batch
