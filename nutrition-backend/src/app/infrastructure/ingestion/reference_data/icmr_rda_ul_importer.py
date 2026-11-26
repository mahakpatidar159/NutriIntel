"""
RDA and Upper Limit importers for ICMR-NIN-style wide-format sheets
(one row per demographic group, one column per nutrient). Genuinely
missing from the foundation phase: `recommended_daily_allowances` and
`upper_limits` tables existed since the very first migration, but had
no importer — the WHO/NIH stubs in the original ARCHITECTURE.md
ingestion pipeline were left unimplemented pending a real source file,
which this phase now provides.

Column-header -> canonical-nutrient-name mapping is hardcoded here
deliberately: it is a *naming* correspondence ("Thiamine" in this
sheet is the same nutrient as "Vitamin B1" in the catalog), not a
scientific value — no RDA/UL amount, threshold, or clinical judgment
is hardcoded. Every actual number is read from the sheet cell.
"""
from dataclasses import dataclass

import openpyxl

from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.reference_data_repository import RDARepository, UpperLimitRepository
from app.infrastructure.db.models.biomarker import RecommendedDailyAllowance, UpperLimit
from app.infrastructure.ingestion.base import ImportSummary
from app.infrastructure.ingestion.reference_data.icmr_demographic_parser import parse_icmr_demographic_label
from app.infrastructure.ingestion.reference_data.importers import _KnowledgeTrackedImporter


@dataclass(frozen=True)
class NutrientColumn:
    header: str
    nutrient_name: str
    unit: str


# --- A2. RDA Summary sheet ---
RDA_NUTRIENT_COLUMNS = [
    NutrientColumn("Protein (g/d)", "Protein", "g"),
    NutrientColumn("Dietary Fibre* (g/d)", "Dietary Fibre", "g"),
    NutrientColumn("Calcium (mg/d)", "Calcium", "mg"),
    NutrientColumn("Magnesium (mg/d)", "Magnesium", "mg"),
    NutrientColumn("Iron (mg/d)", "Iron", "mg"),
    NutrientColumn("Zinc (mg/d)", "Zinc", "mg"),
    NutrientColumn("Iodine (µg/d)", "Iodine", "ug"),
    NutrientColumn("Thiamine (mg/d)", "Vitamin B1", "mg"),
    NutrientColumn("Riboflavin (mg/d)", "Vitamin B2", "mg"),
    NutrientColumn("Niacin (mg/d)", "Vitamin B3", "mg"),
    NutrientColumn("Vit B6 (mg/d)", "Vitamin B6", "mg"),
    NutrientColumn("Folate (µg/d)", "Vitamin B9", "ug"),
    NutrientColumn("Vit B12 (µg/d)", "Vitamin B12", "ug"),
    NutrientColumn("Vit C (mg/d)", "Vitamin C", "mg"),
    NutrientColumn("Vit A (µg/d)", "Vitamin A", "ug"),
    NutrientColumn("Vit D (IU/d)", "Vitamin D", "IU"),
]
RDA_PRIMARY_LABEL_COLUMN = "Category / Age Group"
RDA_SECONDARY_LABEL_COLUMN = "Physical Activity Level"
RDA_ACTIVITY_LEVEL_VALUES = {"sedentary", "moderate", "heavy"}

# --- A6. Tolerable Upper Limits sheet ---
UL_NUTRIENT_COLUMNS = [
    NutrientColumn("Calcium (mg/d)", "Calcium", "mg"),
    NutrientColumn("Magnesium* (mg/d)", "Magnesium", "mg"),
    NutrientColumn("Iron (mg/d)", "Iron", "mg"),
    NutrientColumn("Zinc (mg/d)", "Zinc", "mg"),
    NutrientColumn("Iodine (µg/day)", "Iodine", "ug"),
    NutrientColumn("Niacin (mg/d)", "Vitamin B3", "mg"),
    NutrientColumn("Vit. B6 (mg/d)", "Vitamin B6", "mg"),
    NutrientColumn("Folate (µg/d)", "Vitamin B9", "ug"),
    NutrientColumn("Vit. C (mg/d)", "Vitamin C", "mg"),
    NutrientColumn("Vit. A (µg/d)", "Vitamin A", "ug"),
    NutrientColumn("Vit. D (IU/d)", "Vitamin D", "IU"),
]
UL_PRIMARY_LABEL_COLUMN = "Age Group"
UL_SECONDARY_LABEL_COLUMN = "Category of Work"


# ICMR tables use a dash for "no value established" — that is the absence of
# data, not a failed row, so it is neither extracted nor failed.
NOT_ESTABLISHED_MARKERS = {"-", "--", "\u2014", "\u2013"}


def _is_not_data(header: str, raw_row: dict) -> bool:
    """True when the sheet lacks this column, or the cell is blank / a dash
    marker. Previously every *mapped* column counted as extracted even when
    the sheet didn't contain it, inflating failure counts."""
    if header not in raw_row:
        return True
    value = raw_row[header]
    return value is None or str(value).strip() in ({""} | NOT_ESTABLISHED_MARKERS)


def _read_sheet_rows(file_path: str, sheet_name: str, header_row: int) -> tuple[list[str], list[dict]]:
    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    if sheet_name not in workbook.sheetnames:
        raise ValueError(f"sheet '{sheet_name}' not found; available: {workbook.sheetnames}")
    worksheet = workbook[sheet_name]

    rows_iter = worksheet.iter_rows(values_only=True)
    for _ in range(header_row - 1):
        next(rows_iter, None)
    header = next(rows_iter)
    columns = [str(c).strip() if c is not None else "" for c in header]

    raw_rows = []
    for values in rows_iter:
        if values is None or all(v is None for v in values):
            continue
        raw_rows.append(dict(zip(columns, values)))
    return columns, raw_rows


class IcmrRdaImporter(_KnowledgeTrackedImporter):
    """Dataset: Recommended Daily Allowances, sourced from ICMR-NIN's
    A2 RDA Summary sheet."""

    dataset_name = "recommended_daily_allowances"

    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        rda_repo: RDARepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._nutrient_repo = nutrient_repo
        self._rda_repo = rda_repo

    def run(
        self,
        file_path: str,
        batch_size: int = 1000,
        version_label: str = "unspecified",
        sheet_name: str = "A2. RDA Summary",
        source_label: str = "ICMR-NIN",
    ) -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        _, raw_rows = _read_sheet_rows(file_path, sheet_name, header_row=3)

        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=0,
            errors=[warning] if warning else [],
        )

        for raw_row in raw_rows:
            primary = raw_row.get(RDA_PRIMARY_LABEL_COLUMN)
            secondary = raw_row.get(RDA_SECONDARY_LABEL_COLUMN)
            if not primary:
                continue

            demographic = parse_icmr_demographic_label(str(primary), str(secondary) if secondary else None)
            if demographic is None:
                summary.errors.append(f"could not parse demographic label '{primary}' / '{secondary}'")
                continue

            activity_level = None
            if secondary and str(secondary).strip().lower() in RDA_ACTIVITY_LEVEL_VALUES:
                activity_level = str(secondary).strip().lower()

            for col in RDA_NUTRIENT_COLUMNS:
                if _is_not_data(col.header, raw_row):
                    continue
                summary.records_extracted += 1
                raw_value = raw_row.get(col.header)
                try:
                    amount = float(raw_value)
                except (TypeError, ValueError):
                    summary.records_failed += 1
                    summary.errors.append(f"non-numeric value for {col.nutrient_name} in row '{primary}'")
                    continue

                nutrient = self._nutrient_repo.get_by_name(col.nutrient_name)
                if nutrient is None:
                    summary.records_failed += 1
                    summary.errors.append(f"unknown nutrient '{col.nutrient_name}' - seed the Nutrient Catalog first")
                    continue

                self._rda_repo.add(
                    RecommendedDailyAllowance(
                        nutrient_id=nutrient.id,
                        gender=demographic.gender,
                        age_min_years=demographic.age_min_years,
                        age_max_years=demographic.age_max_years,
                        life_stage=demographic.life_stage,
                        activity_level=activity_level,
                        amount=amount,
                        unit=col.unit,
                        source=source_label,
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
                summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class IcmrUpperLimitImporter(_KnowledgeTrackedImporter):
    """Tolerable Upper Limits, sourced from ICMR-NIN's A6 sheet.
    ICMR reports identical UL values across Sedentary/Moderate/Heavy
    work categories for a given Age Group (ULs are not
    activity-dependent), so only the first occurrence per
    (Age Group, life-stage) pair is imported — later duplicates are
    skipped explicitly rather than silently overwritten."""

    dataset_name = "upper_limits"

    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        upper_limit_repo: UpperLimitRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._nutrient_repo = nutrient_repo
        self._upper_limit_repo = upper_limit_repo

    def run(
        self,
        file_path: str,
        batch_size: int = 1000,
        version_label: str = "unspecified",
        sheet_name: str = "A6. Tolerable Upper Limits",
        source_label: str = "ICMR-NIN",
    ) -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        _, raw_rows = _read_sheet_rows(file_path, sheet_name, header_row=3)

        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=0,
            errors=[warning] if warning else [],
        )

        seen_demographics: set[tuple] = set()

        for raw_row in raw_rows:
            primary = raw_row.get(UL_PRIMARY_LABEL_COLUMN)
            secondary = raw_row.get(UL_SECONDARY_LABEL_COLUMN)
            if not primary:
                continue

            demographic = parse_icmr_demographic_label(str(primary), str(secondary) if secondary else None)
            if demographic is None:
                summary.errors.append(f"could not parse demographic label '{primary}' / '{secondary}'")
                continue

            dedup_key = (demographic.gender, demographic.age_min_years, demographic.age_max_years, demographic.life_stage)
            if dedup_key in seen_demographics:
                continue  # activity-independent duplicate row, skip
            seen_demographics.add(dedup_key)

            for col in UL_NUTRIENT_COLUMNS:
                if _is_not_data(col.header, raw_row):
                    continue
                summary.records_extracted += 1
                raw_value = raw_row.get(col.header)
                try:
                    amount = float(raw_value)
                except (TypeError, ValueError):
                    summary.records_failed += 1
                    summary.errors.append(f"non-numeric value for {col.nutrient_name} in row '{primary}'")
                    continue

                nutrient = self._nutrient_repo.get_by_name(col.nutrient_name)
                if nutrient is None:
                    summary.records_failed += 1
                    summary.errors.append(f"unknown nutrient '{col.nutrient_name}' - seed the Nutrient Catalog first")
                    continue

                self._upper_limit_repo.add(
                    UpperLimit(
                        nutrient_id=nutrient.id,
                        gender=demographic.gender,
                        age_min_years=demographic.age_min_years,
                        age_max_years=demographic.age_max_years,
                        life_stage=demographic.life_stage,
                        amount=amount,
                        unit=col.unit,
                        source=source_label,
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
                summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary
