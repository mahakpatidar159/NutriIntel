"""
Deficiency/Toxicity symptom importers for the real-world wide-format
sheet shape: one row per nutrient, with severity levels split across
separate columns (Deficiency: Mild/Moderate/Severe columns) or a
single ungraded column (Toxicity).

Explodes each source row into one SymptomRow-equivalent persisted
entry per severity level present, reusing the existing
DeficiencySymptom / ExcessSymptom tables and NutrientSymptomRepository
write methods unchanged — only the extraction shape differs from the
flat one-row-per-fact CSV format the original SymptomImporter expects.
"""
import re

import openpyxl

from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.nutrient_knowledge_repository import NutrientSymptomRepository
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.infrastructure.db.models.nutrient_knowledge import DeficiencySymptom, ExcessSymptom
from app.infrastructure.ingestion.base import ImportSummary
from app.infrastructure.ingestion.reference_data.importers import _KnowledgeTrackedImporter


def _resolve_nutrient(nutrient_repo: NutrientRepository, raw_name: str):
    """Tries the exact name first, then the name with any parenthetical
    alias stripped (e.g. 'Vitamin B1 (Thiamin)' -> 'Vitamin B1') —
    this source uses that format throughout, unlike the plain names
    the Nutrient Catalog was seeded with."""
    name = raw_name.strip()
    nutrient = nutrient_repo.get_by_name(name)
    if nutrient is not None:
        return nutrient
    stripped = re.sub(r"\s*\([^)]*\)", "", name).strip()
    return nutrient_repo.get_by_name(stripped)

DEFICIENCY_COLUMN_MAPPING = {
    "Nutrient": "nutrient_name",
    "Mild Deficiency Symptoms": "mild",
    "Moderate Deficiency Symptoms": "moderate",
    "Severe Deficiency Symptoms": "severe",
    "Risk Factors": "risk_factors",
    "Source": "source",
}
TOXICITY_COLUMN_MAPPING = {
    "Nutrient": "nutrient_name",
    "Toxicity Symptoms": "symptoms",
    "Common Causes": "common_causes",
    "Clinical Notes": "clinical_notes",
    "Source": "source",
}


def _read_sheet(file_path: str, sheet_name: str, column_mapping: dict[str, str]) -> list[dict]:
    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    if sheet_name not in workbook.sheetnames:
        raise ValueError(f"sheet '{sheet_name}' not found; available: {workbook.sheetnames}")
    worksheet = workbook[sheet_name]

    rows_iter = worksheet.iter_rows(values_only=True)
    header = next(rows_iter)
    columns = [column_mapping.get(str(c).strip(), str(c).strip()) if c is not None else "" for c in header]

    rows = []
    for values in rows_iter:
        if values is None or all(v is None for v in values):
            continue
        rows.append(dict(zip(columns, values)))
    return rows


class WideDeficiencySymptomImporter(_KnowledgeTrackedImporter):
    """Dataset #6: Deficiency Symptoms (wide, Mild/Moderate/Severe columns)."""

    dataset_name = "deficiency_symptoms"

    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        symptom_repo: NutrientSymptomRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._nutrient_repo = nutrient_repo
        self._symptom_repo = symptom_repo

    def run(
        self,
        file_path: str,
        batch_size: int = 1000,
        version_label: str = "unspecified",
        sheet_name: str = "Deficiency_Symptomps",
    ) -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        raw_rows = _read_sheet(file_path, sheet_name, DEFICIENCY_COLUMN_MAPPING)

        summary = ImportSummary(
            dataset_name=self.dataset_name, records_extracted=0, errors=[warning] if warning else []
        )

        for raw_row in raw_rows:
            nutrient_name = raw_row.get("nutrient_name")
            if not nutrient_name:
                continue
            nutrient = _resolve_nutrient(self._nutrient_repo, str(nutrient_name))
            risk_factors = raw_row.get("risk_factors")
            source = raw_row.get("source") or "unknown"

            for severity, column_key in (("mild", "mild"), ("moderate", "moderate"), ("severe", "severe")):
                summary.records_extracted += 1
                text = raw_row.get(column_key)
                if not text:
                    summary.records_failed += 1
                    continue
                if nutrient is None:
                    summary.records_failed += 1
                    summary.errors.append(f"unknown nutrient '{nutrient_name}'")
                    continue
                self._symptom_repo.add_deficiency_symptom(
                    DeficiencySymptom(
                        nutrient_id=nutrient.id,
                        symptom=str(text).strip(),
                        severity=severity,
                        description=str(risk_factors).strip() if risk_factors else None,
                        source=str(source).strip()[:50] or "unknown",
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
                summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class WideToxicitySymptomImporter(_KnowledgeTrackedImporter):
    """Dataset #7: Toxicity Symptoms (single ungraded column per
    nutrient — severity defaults to 'moderate' since the source
    doesn't grade it, documented explicitly rather than guessed)."""

    dataset_name = "toxicity_symptoms"
    DEFAULT_SEVERITY = "moderate"

    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        symptom_repo: NutrientSymptomRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._nutrient_repo = nutrient_repo
        self._symptom_repo = symptom_repo

    def run(
        self,
        file_path: str,
        batch_size: int = 1000,
        version_label: str = "unspecified",
        sheet_name: str = "toxicity_symptomps",
    ) -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        raw_rows = _read_sheet(file_path, sheet_name, TOXICITY_COLUMN_MAPPING)

        summary = ImportSummary(
            dataset_name=self.dataset_name, records_extracted=len(raw_rows), errors=[warning] if warning else []
        )

        for raw_row in raw_rows:
            nutrient_name = raw_row.get("nutrient_name")
            symptoms_text = raw_row.get("symptoms")
            if not nutrient_name or not symptoms_text:
                summary.records_failed += 1
                continue
            nutrient = _resolve_nutrient(self._nutrient_repo, str(nutrient_name))
            if nutrient is None:
                summary.records_failed += 1
                summary.errors.append(f"unknown nutrient '{nutrient_name}'")
                continue

            common_causes = raw_row.get("common_causes")
            clinical_notes = raw_row.get("clinical_notes")
            description_parts = [p for p in (common_causes, clinical_notes) if p]
            source = raw_row.get("source") or "unknown"

            self._symptom_repo.add_excess_symptom(
                ExcessSymptom(
                    nutrient_id=nutrient.id,
                    symptom=str(symptoms_text).strip(),
                    severity=self.DEFAULT_SEVERITY,
                    description=" | ".join(str(p).strip() for p in description_parts) or None,
                    source=str(source).strip()[:50] or "unknown",
                    knowledge_source_id=batch.knowledge_source_id,
                )
            )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary
