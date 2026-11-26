"""
End-to-end ETL tests: CSV file -> validation -> natural-key
resolution -> persisted ORM object -> KnowledgeImportBatch bookkeeping
— exercised against in-memory fake repositories (no database needed),
proving the importer logic independent of infrastructure.
"""
import uuid
from pathlib import Path

from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.infrastructure.ingestion.reference_data.importers import (
    BiomarkerNutrientMappingImporter,
    ReferenceRangeImporter,
)


class _Entity:
    def __init__(self, id_, name):
        self.id = id_
        self.name = name


class FakeBiomarkerRepo(BiomarkerRepository):
    def add(self, biomarker):
        biomarker.id = uuid.uuid4()
        self._by_name[biomarker.name] = biomarker
        return biomarker

    def __init__(self, names: list[str] = ()):
        self._by_name = {n: _Entity(uuid.uuid4(), n) for n in names}
        self.saved_ranges = []

    def get_by_id(self, biomarker_id):
        return next((b for b in self._by_name.values() if b.id == biomarker_id), None)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self):
        return list(self._by_name.values())

    def get_reference_range(self, *a, **kw):
        return None

    def add_reference_range(self, rr):
        rr.id = uuid.uuid4()
        self.saved_ranges.append(rr)
        return rr


class FakeNutrientRepo(NutrientRepository):
    def __init__(self, names: list[str]):
        self._by_name = {n: _Entity(uuid.uuid4(), n) for n in names}

    def get_by_id(self, nutrient_id):
        return next((n for n in self._by_name.values() if n.id == nutrient_id), None)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self, limit=100, offset=0):
        return list(self._by_name.values())

    def add(self, nutrient):
        return nutrient


class FakeMappingRepo(BiomarkerNutrientMappingRepository):
    def __init__(self):
        self.saved = []

    def get_nutrients_for_biomarker(self, biomarker_id):
        return [m for m in self.saved if m.biomarker_id == biomarker_id]

    def get_biomarkers_for_nutrient(self, nutrient_id):
        return [m for m in self.saved if m.nutrient_id == nutrient_id]

    def add(self, mapping):
        mapping.id = uuid.uuid4()
        self.saved.append(mapping)
        return mapping


class FakeSourceRepo(KnowledgeSourceRepository):
    def __init__(self):
        self.sources = {}

    def get_by_id(self, source_id):
        return self.sources.get(source_id)

    def get_by_dataset_and_version(self, dataset_name, version_label):
        return next(
            (s for s in self.sources.values() if s.dataset_name == dataset_name and s.version_label == version_label),
            None,
        )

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


def test_reference_range_importer_loads_valid_rows_and_rejects_unknown_biomarker(tmp_path: Path):
    csv_path = tmp_path / "ranges.csv"
    csv_path.write_text(
        "biomarker_name,gender,age_min_years,age_max_years,low_threshold,high_threshold,"
        "severely_low_threshold,unit,source\n"
        "Ferritin,female,18,45,20,250,10,ng/mL,WHO\n"
        "Unobtainium,male,18,99,1,2,,mg/dL,WHO\n"  # unknown biomarker
    )

    biomarker_repo = FakeBiomarkerRepo(["Ferritin"])
    source_repo = FakeSourceRepo()
    batch_repo = FakeBatchRepo()

    importer = ReferenceRangeImporter(biomarker_repo, source_repo, batch_repo)
    summary = importer.run(str(csv_path), version_label="2023")

    assert summary.records_loaded == 1
    assert summary.records_failed == 1
    assert len(biomarker_repo.saved_ranges) == 1
    assert biomarker_repo.saved_ranges[0].gender == "female"


def test_reference_range_importer_links_to_registered_knowledge_source(tmp_path: Path):
    from app.infrastructure.db.models.knowledge_registry import KnowledgeSource

    csv_path = tmp_path / "ranges.csv"
    csv_path.write_text(
        "biomarker_name,gender,age_min_years,age_max_years,low_threshold,high_threshold,"
        "severely_low_threshold,unit,source\n"
        "Ferritin,female,18,45,20,250,10,ng/mL,WHO\n"
    )

    biomarker_repo = FakeBiomarkerRepo(["Ferritin"])
    source_repo = FakeSourceRepo()
    batch_repo = FakeBatchRepo()
    registered = source_repo.add(
        KnowledgeSource(dataset_name="biomarker_reference_ranges", publisher="WHO", version_label="2023")
    )

    importer = ReferenceRangeImporter(biomarker_repo, source_repo, batch_repo)
    importer.run(str(csv_path), version_label="2023")

    assert biomarker_repo.saved_ranges[0].knowledge_source_id == registered.id
    assert batch_repo.batches[0].status == "success"
    assert batch_repo.batches[0].rows_loaded == 1


def test_biomarker_nutrient_mapping_importer_resolves_both_entities(tmp_path: Path):
    csv_path = tmp_path / "mappings.csv"
    csv_path.write_text(
        "biomarker_name,nutrient_name,direction,inference_strength,rationale,source\n"
        "Ferritin,Iron,low_indicates_deficiency,0.9,direct storage marker,WHO\n"
        "Hemoglobin,Iron,low_indicates_deficiency,0.7,functional marker,WHO\n"
    )

    biomarker_repo = FakeBiomarkerRepo(["Ferritin", "Hemoglobin"])
    nutrient_repo = FakeNutrientRepo(["Iron"])
    mapping_repo = FakeMappingRepo()
    source_repo = FakeSourceRepo()
    batch_repo = FakeBatchRepo()

    importer = BiomarkerNutrientMappingImporter(
        biomarker_repo, nutrient_repo, mapping_repo, source_repo, batch_repo
    )
    summary = importer.run(str(csv_path), version_label="2023")

    assert summary.records_loaded == 2
    assert summary.records_failed == 0
    assert len(mapping_repo.saved) == 2
    assert all(m.nutrient_id == nutrient_repo.get_by_name("Iron").id for m in mapping_repo.saved)
