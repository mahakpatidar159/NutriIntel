"""
Tests for the real-world wide-format importers added this session:
  - FoodInteractionSourceImporter (routes rows to nutrient_interactions
    vs. drug_food_interactions)
  - WideDeficiencySymptomImporter / WideToxicitySymptomImporter
    (explode Mild/Moderate/Severe columns into separate rows)
  - WideFoodAliasImporter (explodes per-language alias columns)

Also documents, via a failing test, the known Food Alias name-matching
gap (0/31 loaded against the real file): colloquial alias-sheet names
don't exact-match the formal names foods were seeded with, and no
fuzzy matching was built deliberately (see HANDOFF.md gap #1).

All exercised against in-memory fake repositories; no live database.
"""
import uuid

import openpyxl
import pytest

from app.domain.repositories.condition_and_alias_repository import FoodAliasRepository
from app.domain.repositories.food_drug_interaction_repository import DrugFoodInteractionRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.interaction_repository import InteractionRepository
from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.nutrient_knowledge_repository import NutrientSymptomRepository
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.substance_repository import SubstanceRepository
from app.infrastructure.ingestion.reference_data.food_interaction_source_importer import (
    FoodInteractionSourceImporter,
)
from app.infrastructure.ingestion.reference_data.wide_food_alias_importer import WideFoodAliasImporter
from app.infrastructure.ingestion.reference_data.wide_symptom_importer import (
    WideDeficiencySymptomImporter,
    WideToxicitySymptomImporter,
)


def _write_workbook(path, sheet_name, header, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(header)
    for row in rows:
        ws.append(row)
    wb.save(path)


class _Entity:
    def __init__(self, id_, name):
        self.id = id_
        self.name = name


class FakeNutrientRepo(NutrientRepository):
    def __init__(self, names):
        self._by_name = {n: _Entity(uuid.uuid4(), n) for n in names}

    def get_by_id(self, nutrient_id):
        return next((n for n in self._by_name.values() if n.id == nutrient_id), None)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self, limit=100, offset=0):
        return list(self._by_name.values())

    def add(self, nutrient):
        return nutrient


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
        entity = _Entity(None, name)
        entity.category = category
        return self.add(entity)


class FakeInteractionRepo(InteractionRepository):
    def __init__(self):
        self.saved = []

    def get_interactions_for_nutrient(self, nutrient_id):
        return [i for i in self.saved if i.nutrient_id == nutrient_id]

    def get_interaction_between(self, nutrient_id, other_nutrient_id):
        return None

    def add(self, interaction):
        interaction.id = uuid.uuid4()
        self.saved.append(interaction)
        return interaction


class FakeDrugFoodRepo(DrugFoodInteractionRepository):
    def __init__(self):
        self.saved = []

    def get_interactions_for_drug(self, drug_substance_id):
        return [i for i in self.saved if i.drug_substance_id == drug_substance_id]

    def get_interactions_for_nutrient(self, nutrient_id):
        return [i for i in self.saved if i.nutrient_id == nutrient_id]

    def add(self, interaction):
        interaction.id = uuid.uuid4()
        self.saved.append(interaction)
        return interaction


class FakeSymptomRepo(NutrientSymptomRepository):
    def __init__(self):
        self.deficiency = []
        self.excess = []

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


class FakeFoodRepo(FoodRepository):
    def __init__(self, names):
        self._by_name = {n: _Entity(uuid.uuid4(), n) for n in names}

    def get_by_id(self, food_id):
        return next((f for f in self._by_name.values() if f.id == food_id), None)

    def get_by_source_ref(self, source, source_ref_id):
        return None

    def get_by_name(self, name):
        return self._by_name.get(name)

    def search_by_name(self, query, limit=20, offset=0):
        return [f for f in self._by_name.values() if query.lower() in f.name.lower()]

    def list_by_category(self, category_id, limit=20, offset=0):
        return []

    def add(self, food):
        return food

    def update(self, food):
        return food

    def delete(self, food_id):
        return None


class FakeAliasRepo(FoodAliasRepository):
    def __init__(self):
        self.saved = []

    def get_by_alias_name(self, alias_name):
        return next((a for a in self.saved if a.alias_name.lower() == alias_name.lower()), None)

    def list_for_food(self, food_id):
        return [a for a in self.saved if a.food_id == food_id]

    def add(self, alias):
        alias.id = uuid.uuid4()
        self.saved.append(alias)
        return alias


class FakeSourceRepo(KnowledgeSourceRepository):
    def __init__(self):
        self.sources = {}

    def get_by_id(self, source_id):
        return self.sources.get(source_id)

    def get_by_dataset_and_version(self, dataset_name, version_label):
        return None

    def add(self, source):
        source.id = uuid.uuid4()
        self.sources[source.id] = source
        return source


class FakeBatchRepo(KnowledgeImportBatchRepository):
    def list_recent(self, limit: int = 50):
        return list(getattr(self, "batches", []))[:limit]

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


# --- FoodInteractionSourceImporter ---

def test_food_interaction_importer_routes_drug_row_to_drug_food_interactions(tmp_path):
    path = tmp_path / "interactions.xlsx"
    _write_workbook(
        path,
        "food_interaction",
        ["Nutrient", "Interacting Food/Nutrient", "Interaction Type", "Effect",
         "Recommendation", "Evidence Level", "Source"],
        [["Vitamin K", "Warfarin (medication)", "antagonist medications",
          "reduces anticoagulant effect", "keep intake consistent", "strong", "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Vitamin K"])
    drug_repo = FakeDrugFoodRepo()
    importer = FoodInteractionSourceImporter(
        nutrient_repo, FakeSubstanceRepo(), FakeInteractionRepo(), drug_repo,
        FakeSourceRepo(), FakeBatchRepo(),
    )
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert len(drug_repo.saved) == 1
    assert drug_repo.saved[0].severity == "serious"  # "strong" evidence -> serious


def test_food_interaction_importer_routes_nutrient_pair_to_nutrient_interactions(tmp_path):
    path = tmp_path / "interactions.xlsx"
    _write_workbook(
        path,
        "food_interaction",
        ["Nutrient", "Interacting Food/Nutrient", "Interaction Type", "Effect",
         "Recommendation", "Evidence Level", "Source"],
        [["Iron", "Vitamin C", "enhancer", "improves absorption", "pair together", "moderate", "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Iron", "Vitamin C"])
    interaction_repo = FakeInteractionRepo()
    importer = FoodInteractionSourceImporter(
        nutrient_repo, FakeSubstanceRepo(), interaction_repo, FakeDrugFoodRepo(),
        FakeSourceRepo(), FakeBatchRepo(),
    )
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert interaction_repo.saved[0].interaction_type == "synergistic"
    assert interaction_repo.saved[0].related_nutrient_id == nutrient_repo.get_by_name("Vitamin C").id


def test_food_interaction_importer_routes_non_nutrient_counterpart_to_substance(tmp_path):
    path = tmp_path / "interactions.xlsx"
    _write_workbook(
        path,
        "food_interaction",
        ["Nutrient", "Interacting Food/Nutrient", "Interaction Type", "Effect",
         "Recommendation", "Evidence Level", "Source"],
        [["Iron", "Tea (tannins)", "inhibitor", "reduces absorption", "avoid with meals", "weak", "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Iron"])
    substance_repo = FakeSubstanceRepo()
    interaction_repo = FakeInteractionRepo()
    importer = FoodInteractionSourceImporter(
        nutrient_repo, substance_repo, interaction_repo, FakeDrugFoodRepo(),
        FakeSourceRepo(), FakeBatchRepo(),
    )
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert interaction_repo.saved[0].interaction_type == "antagonistic"
    assert interaction_repo.saved[0].related_substance_id is not None
    assert substance_repo.get_by_name("Tea").category == "beverage_compound"


def test_food_interaction_importer_resolves_nutrient_name_alias(tmp_path):
    """'Folate' (this source's label) should resolve to the catalog's
    'Vitamin B9' entry via NUTRIENT_NAME_ALIASES."""
    path = tmp_path / "interactions.xlsx"
    _write_workbook(
        path,
        "food_interaction",
        ["Nutrient", "Interacting Food/Nutrient", "Interaction Type", "Effect",
         "Recommendation", "Evidence Level", "Source"],
        [["Folate", "Zinc", "inhibitor", "reduces absorption", "n/a", "moderate", "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Vitamin B9", "Zinc"])
    importer = FoodInteractionSourceImporter(
        nutrient_repo, FakeSubstanceRepo(), FakeInteractionRepo(), FakeDrugFoodRepo(),
        FakeSourceRepo(), FakeBatchRepo(),
    )
    summary = importer.run(str(path))
    assert summary.records_loaded == 1
    assert summary.records_failed == 0


def test_food_interaction_importer_reports_unknown_subject_nutrient(tmp_path):
    path = tmp_path / "interactions.xlsx"
    _write_workbook(
        path,
        "food_interaction",
        ["Nutrient", "Interacting Food/Nutrient", "Interaction Type", "Effect",
         "Recommendation", "Evidence Level", "Source"],
        [["Unobtainium", "Zinc", "inhibitor", "n/a", "n/a", "moderate", "NIH"]],
    )
    importer = FoodInteractionSourceImporter(
        FakeNutrientRepo(["Zinc"]), FakeSubstanceRepo(), FakeInteractionRepo(), FakeDrugFoodRepo(),
        FakeSourceRepo(), FakeBatchRepo(),
    )
    summary = importer.run(str(path))
    assert summary.records_loaded == 0
    assert summary.records_failed == 1


# --- WideDeficiencySymptomImporter ---

def test_wide_deficiency_symptom_importer_explodes_severity_columns(tmp_path):
    path = tmp_path / "symptoms.xlsx"
    _write_workbook(
        path,
        "Deficiency_Symptomps",
        ["Nutrient", "Mild Deficiency Symptoms", "Moderate Deficiency Symptoms",
         "Severe Deficiency Symptoms", "Risk Factors", "Source"],
        [["Iron", "fatigue", "pallor", "severe anemia", "poor diet", "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Iron"])
    symptom_repo = FakeSymptomRepo()
    importer = WideDeficiencySymptomImporter(nutrient_repo, symptom_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 3
    severities = {s.severity for s in symptom_repo.deficiency}
    assert severities == {"mild", "moderate", "severe"}


def test_wide_deficiency_symptom_importer_resolves_parenthetical_nutrient_alias(tmp_path):
    path = tmp_path / "symptoms.xlsx"
    _write_workbook(
        path,
        "Deficiency_Symptomps",
        ["Nutrient", "Mild Deficiency Symptoms", "Moderate Deficiency Symptoms",
         "Severe Deficiency Symptoms", "Risk Factors", "Source"],
        [["Vitamin B1 (Thiamin)", "irritability", "", "beriberi", None, "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Vitamin B1"])
    symptom_repo = FakeSymptomRepo()
    importer = WideDeficiencySymptomImporter(nutrient_repo, symptom_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    # mild + severe populated, moderate blank -> counted as failed (missing text)
    assert summary.records_loaded == 2
    assert summary.records_failed == 1


def test_wide_deficiency_symptom_importer_reports_unknown_nutrient(tmp_path):
    path = tmp_path / "symptoms.xlsx"
    _write_workbook(
        path,
        "Deficiency_Symptomps",
        ["Nutrient", "Mild Deficiency Symptoms", "Moderate Deficiency Symptoms",
         "Severe Deficiency Symptoms", "Risk Factors", "Source"],
        [["Unobtainium", "x", "y", "z", None, "NIH"]],
    )
    importer = WideDeficiencySymptomImporter(FakeNutrientRepo([]), FakeSymptomRepo(), FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))
    assert summary.records_loaded == 0
    assert summary.records_failed == 3
    assert any("unknown nutrient" in e for e in summary.errors)


# --- WideToxicitySymptomImporter ---

def test_wide_toxicity_symptom_importer_defaults_severity_to_moderate(tmp_path):
    path = tmp_path / "toxicity.xlsx"
    _write_workbook(
        path,
        "toxicity_symptomps",
        ["Nutrient", "Toxicity Symptoms", "Common Causes", "Clinical Notes", "Source"],
        [["Vitamin A", "nausea, blurred vision", "supplement overuse", "monitor liver enzymes", "NIH"]],
    )
    nutrient_repo = FakeNutrientRepo(["Vitamin A"])
    symptom_repo = FakeSymptomRepo()
    importer = WideToxicitySymptomImporter(nutrient_repo, symptom_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert symptom_repo.excess[0].severity == "moderate"
    assert "supplement overuse" in symptom_repo.excess[0].description
    assert "monitor liver enzymes" in symptom_repo.excess[0].description


def test_wide_toxicity_symptom_importer_fails_row_missing_symptoms_text(tmp_path):
    path = tmp_path / "toxicity.xlsx"
    _write_workbook(
        path,
        "toxicity_symptomps",
        ["Nutrient", "Toxicity Symptoms", "Common Causes", "Clinical Notes", "Source"],
        [["Vitamin A", None, "overuse", None, "NIH"]],
    )
    importer = WideToxicitySymptomImporter(
        FakeNutrientRepo(["Vitamin A"]), FakeSymptomRepo(), FakeSourceRepo(), FakeBatchRepo()
    )
    summary = importer.run(str(path))
    assert summary.records_loaded == 0
    assert summary.records_failed == 1


# --- WideFoodAliasImporter ---

def test_wide_food_alias_importer_explodes_language_columns(tmp_path):
    path = tmp_path / "aliases.xlsx"
    _write_workbook(
        path,
        "food_aliases",
        ["Standard Name", "English Alias", "Hindi Name", "Regional/Common Names"],
        [["Eggplant", "Eggplant / Aubergine", "Baingan", "Vankaya (Telugu), Kathirikai (Tamil)"]],
    )
    food_repo = FakeFoodRepo(["Eggplant"])
    alias_repo = FakeAliasRepo()
    importer = WideFoodAliasImporter(food_repo, alias_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    # "Eggplant" (split from "Eggplant / Aubergine") is skipped since it
    # duplicates the food's own canonical name; the other 4 are saved.
    assert summary.records_loaded == 4
    names = {a.alias_name for a in alias_repo.saved}
    assert names == {"Aubergine", "Baingan", "Vankaya", "Kathirikai"}
    langs = {a.alias_name: a.language_code for a in alias_repo.saved}
    assert langs["Vankaya"] == "te"
    assert langs["Kathirikai"] == "ta"


def test_wide_food_alias_importer_skips_alias_matching_canonical_name(tmp_path):
    """The 'Eggplant' English alias duplicates the food's own
    canonical name -> should not be saved as an alias."""
    path = tmp_path / "aliases.xlsx"
    _write_workbook(
        path,
        "food_aliases",
        ["Standard Name", "English Alias", "Hindi Name", "Regional/Common Names"],
        [["Eggplant", "Eggplant", None, None]],
    )
    food_repo = FakeFoodRepo(["Eggplant"])
    alias_repo = FakeAliasRepo()
    importer = WideFoodAliasImporter(food_repo, alias_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 0
    assert summary.records_failed == 1


def test_wide_food_alias_importer_documents_the_known_name_mismatch_gap(tmp_path):
    """Reproduces HANDOFF.md gap #1: the alias sheet's colloquial
    'Standard Name' ('Brinjal') doesn't exact-match the formal name
    Foods were actually seeded with ('Eggplant, purple (Solanum
    melongena)') — zero fuzzy matching is intentional, so this must
    surface as an explicit failure, never a silent guess."""
    path = tmp_path / "aliases.xlsx"
    _write_workbook(
        path,
        "food_aliases",
        ["Standard Name", "English Alias", "Hindi Name", "Regional/Common Names"],
        [["Brinjal", "Aubergine", "Baingan", None]],
    )
    food_repo = FakeFoodRepo(["Eggplant, purple (Solanum melongena)"])
    alias_repo = FakeAliasRepo()
    importer = WideFoodAliasImporter(food_repo, alias_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 0
    assert summary.records_failed == 1
    assert any("unknown food 'Brinjal'" in e for e in summary.errors)


def test_wide_food_alias_importer_rejects_duplicate_alias_across_foods(tmp_path):
    path = tmp_path / "aliases.xlsx"
    _write_workbook(
        path,
        "food_aliases",
        ["Standard Name", "English Alias", "Hindi Name", "Regional/Common Names"],
        [
            ["Eggplant", "Aubergine", None, None],
            ["Zucchini", "Aubergine", None, None],  # same alias text claimed twice
        ],
    )
    food_repo = FakeFoodRepo(["Eggplant", "Zucchini"])
    alias_repo = FakeAliasRepo()
    importer = WideFoodAliasImporter(food_repo, alias_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert summary.records_failed == 1
    assert any("already registered" in e for e in summary.errors)


# --- alias -> food resolution: unambiguous prefix only (added in runtime audit) ---

def _alias_run(tmp_path, standard_name, food_names):
    path = tmp_path / "aliases.xlsx"
    _write_workbook(
        path, "food_aliases",
        ["Standard Name", "English Alias", "Hindi Name", "Regional/Common Names"],
        [[standard_name, "Pearl millet", None, None]],
    )
    importer = WideFoodAliasImporter(FakeFoodRepo(food_names), FakeAliasRepo(), FakeSourceRepo(), FakeBatchRepo())
    return importer.run(str(path))


def test_alias_importer_accepts_a_single_unambiguous_prefix_match(tmp_path):
    summary = _alias_run(tmp_path, "Bajra", ["Bajra (Pennisetum typhoideum)", "Bajra flour, other"[:0] or "Ragi (Eleusine coracana)"])
    assert summary.records_loaded == 1
    assert summary.records_failed == 0


def test_alias_importer_refuses_to_guess_between_several_prefix_matches(tmp_path):
    summary = _alias_run(tmp_path, "Brinjal", ["Brinjal-1 (Solanum melongena)", "Brinjal-2 (Solanum melongena)"])
    assert summary.records_loaded == 0
    assert any("ambiguous food 'Brinjal': 2 foods" in e for e in summary.errors)


def test_alias_importer_prefix_must_be_a_whole_word(tmp_path):
    summary = _alias_run(tmp_path, "Rice", ["Ricebran oil"])
    assert summary.records_loaded == 0
    assert any("unknown food 'Rice'" in e for e in summary.errors)
