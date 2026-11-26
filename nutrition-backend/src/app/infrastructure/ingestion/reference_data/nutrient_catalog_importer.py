"""
Nutrient Catalog importer.

Not one of the original 10 knowledge-base datasets, but every one of
them resolves a `nutrient_name` string against the `nutrients` table
(NutrientRepository.get_by_name) — so an empty catalog blocks every
other importer. This importer seeds that catalog from a plain
name+unit dataset (the shape real sources like a "nutrients" sheet
export naturally take).

`nutrient_type` (macronutrient/vitamin/mineral/trace_element/other)
is a taxonomy label, not a scientific quantity — classifying "Vitamin
C" as type "vitamin" doesn't encode an RDA, threshold, or clinical
fact, so inferring it from the name via NUTRIENT_TYPE_KEYWORDS below
doesn't violate the "never hardcode scientific values" rule the same
way a default RDA number would. Unrecognized names default to
"other" rather than a guessed specific type.
"""
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.infrastructure.db.models.nutrient import Nutrient
from app.infrastructure.ingestion.base import DatasetImporter, ImportSummary
from app.infrastructure.ingestion.reference_data.generic_csv_loader import (
    ReferenceDataCsvReader,
    ReferenceDataExcelReader,
)
from app.infrastructure.ingestion.reference_data.row_schemas import NutrientCatalogRow

# Keyword -> taxonomy label. Checked in order; first match wins. This
# is classification only — no amounts, thresholds, or RDAs live here.
NUTRIENT_TYPE_KEYWORDS: list[tuple[str, str]] = [
    ("energy", "other"),
    ("water", "other"),
    ("protein", "macronutrient"),
    ("fat", "macronutrient"),
    ("carbohydrate", "macronutrient"),
    ("fibre", "macronutrient"),
    ("fiber", "macronutrient"),
    ("vitamin", "vitamin"),
    ("calcium", "mineral"),
    ("magnesium", "mineral"),
    ("phosphorus", "mineral"),
    ("potassium", "mineral"),
    ("sodium", "mineral"),
    ("iron", "trace_element"),
    ("zinc", "trace_element"),
    ("copper", "trace_element"),
    ("manganese", "trace_element"),
    ("selenium", "trace_element"),
    ("iodine", "trace_element"),
]


def infer_nutrient_type(name: str) -> str:
    lowered = name.lower()
    for keyword, nutrient_type in NUTRIENT_TYPE_KEYWORDS:
        if keyword in lowered:
            return nutrient_type
    return "other"


NUTRIENTS_SHEET_COLUMN_MAPPING = {
    "Nutrient Name": "nutrient_name",
    "Unit": "unit",
}


class NutrientCatalogImporter(DatasetImporter):
    dataset_name = "nutrient_catalog"

    def __init__(self, nutrient_repo: NutrientRepository) -> None:
        self._nutrient_repo = nutrient_repo
        self._csv_reader = ReferenceDataCsvReader()
        self._excel_reader = ReferenceDataExcelReader()

    def run(self, file_path: str, batch_size: int = 1000, sheet_name: str | None = None) -> ImportSummary:
        if sheet_name:
            rows, row_errors = self._excel_reader.read_and_validate(
                file_path, sheet_name, NutrientCatalogRow, column_mapping=NUTRIENTS_SHEET_COLUMN_MAPPING
            )
        else:
            rows, row_errors = self._csv_reader.read_and_validate(
                file_path, NutrientCatalogRow, column_mapping=NUTRIENTS_SHEET_COLUMN_MAPPING
            )

        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors],
        )

        for row in rows:
            existing = self._nutrient_repo.get_by_name(row.nutrient_name)
            if existing is not None:
                summary.records_failed += 1
                summary.errors.append(f"nutrient '{row.nutrient_name}' already exists")
                continue
            self._nutrient_repo.add(
                Nutrient(
                    name=row.nutrient_name,
                    unit=row.unit,
                    nutrient_type=row.nutrient_type or infer_nutrient_type(row.nutrient_name),
                    description=row.description,
                )
            )
            summary.records_loaded += 1

        return summary
