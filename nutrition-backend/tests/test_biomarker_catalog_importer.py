"""Biomarker catalog importer + ingestion job runner (added in the runtime audit).

Before these existed nothing in the codebase could create a BloodBiomarker row,
so reference ranges, biomarker->nutrient mappings and blood reports could never
load against a real database.
"""
import logging
import uuid

import pytest

from app.infrastructure.ingestion.base import ImportSummary
from app.infrastructure.ingestion.job_runner import run_import_job
from app.infrastructure.ingestion.reference_data.importers import BiomarkerCatalogImporter
from tests.test_knowledge_base_importers import FakeBatchRepo, FakeBiomarkerRepo, FakeSourceRepo
from tests.test_wide_format_importers import FakeNutrientRepo


def _csv(tmp_path, body):
    p = tmp_path / "catalog.csv"
    p.write_text("biomarker_name,unit,panel,description,related_nutrient_name\n" + body)
    return str(p)


def _importer(nutrients=()):
    biomarkers, batches = FakeBiomarkerRepo(), FakeBatchRepo()
    return BiomarkerCatalogImporter(biomarkers, FakeNutrientRepo(list(nutrients)), FakeSourceRepo(), batches), biomarkers, batches


def test_catalog_importer_creates_biomarkers_and_records_batch_without_registered_source(tmp_path):
    importer, biomarkers, batches = _importer()
    summary = importer.run(_csv(tmp_path, "Ferritin,ng/mL,,,\nHemoglobin,g/dL,,,\n"))
    assert summary.records_loaded == 2 and summary.records_failed == 0
    assert biomarkers.get_by_name("Ferritin").unit == "ng/mL"
    # no registered source -> batch must still be recorded, identifiable by dataset_name
    assert batches.batches[0].knowledge_source_id is None
    assert batches.batches[0].dataset_name == "biomarker_catalog"


def test_catalog_importer_rejects_duplicate_and_unknown_related_nutrient(tmp_path):
    importer, biomarkers, _ = _importer(nutrients=["Iron"])
    summary = importer.run(_csv(tmp_path, "Ferritin,ng/mL,,,Iron\nFerritin,ng/mL,,,\nB12,pg/mL,,,Cobalamin\n"))
    assert summary.records_loaded == 1
    assert summary.records_failed == 2
    assert biomarkers.get_by_name("Ferritin").related_nutrient_id is not None
    assert any("already exists" in e for e in summary.errors)
    assert any("unknown related nutrient 'Cobalamin'" in e for e in summary.errors)


class _Boom:
    dataset_name = "boom"

    def run(self):
        raise RuntimeError("db exploded")


class _Ok:
    dataset_name = "ok"

    def run(self, x):
        return ImportSummary(dataset_name="ok", records_extracted=3, records_loaded=2, records_failed=1, errors=["bad row"])


def test_job_runner_logs_and_reraises_a_crash(caplog):
    with caplog.at_level(logging.ERROR, logger="app.ingestion"), pytest.raises(RuntimeError):
        run_import_job(_Boom())
    assert "Import job 'boom' crashed" in caplog.text


def test_job_runner_logs_outcome_and_returns_summary(caplog):
    with caplog.at_level(logging.WARNING, logger="app.ingestion"):
        summary = run_import_job(_Ok(), 1)
    assert summary.records_loaded == 2
    assert "extracted=3 loaded=2 failed=1" in caplog.text and "bad row" in caplog.text
