"""
Concrete importers for the Scientific Knowledge Base datasets.

Each importer implements the existing `DatasetImporter` contract
(base.py, from the foundation-phase ingestion pipeline) so it plugs
into the same `registry.py` / `/api/v1/ingestion/{dataset_name}/import`
mechanism as the food-composition importers (USDA/IFCT/WHO/NIH) —
operators use one consistent API regardless of which of the 14
supported datasets they're loading.

Pattern per importer:
  1. ReferenceDataCsvReader validates every row against its Pydantic
     schema (generic_csv_loader.py + row_schemas.py) — rows that fail
     validation are recorded as failures and never reach step 2.
  2. Natural-key fields (biomarker_name, nutrient_name, ...) are
     resolved to existing UUIDs via repositories. A name that doesn't
     resolve to an existing row is also recorded as a failure — this
     importer never creates the entity it's annotating (e.g. it won't
     silently create a new Nutrient just because a symptom CSV
     misspelled one), only the knowledge fact about it.
  3. Resolved rows are converted to ORM instances and persisted via
     repository `add`, tagged with the KnowledgeImportBatch this run
     created.

Only datasets with all required repositories already built are wired
here end-to-end (Knowledge Registry, Reference Ranges, Biomarker-
Nutrient Mapping, Deficiency/Toxicity Symptoms, Serving Sizes, Food
Aliases). Food Interactions, Drug-Food Interactions, and Disease
Rules follow the identical pattern but additionally need a
FoodCategoryRepository / Substance-resolution helper not yet built —
see KNOWLEDGE_BASE.md for their documented (not-yet-wired) import
format, consistent with how IFCT/WHO/NIH were scaffolded in the
food-composition pipeline.
"""
from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.domain.repositories.condition_and_alias_repository import FoodAliasRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.nutrient_knowledge_repository import NutrientSymptomRepository
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.domain.repositories.serving_size_repository import ServingSizeRepository
from app.infrastructure.db.models.biomarker import BloodBiomarker, ReferenceRange
from app.infrastructure.db.models.biomarker_nutrient_mapping import BiomarkerNutrientMapping
from app.infrastructure.db.models.food_alias import FoodAlias
from app.infrastructure.db.models.knowledge_registry import KnowledgeImportBatch, KnowledgeSource
from app.infrastructure.db.models.nutrient import ServingSize
from app.infrastructure.db.models.nutrient_knowledge import DeficiencySymptom, ExcessSymptom
from app.infrastructure.ingestion.base import DatasetImporter, ImportSummary
from app.infrastructure.ingestion.reference_data.generic_csv_loader import ReferenceDataCsvReader
from app.infrastructure.ingestion.reference_data.row_schemas import (
    BiomarkerCatalogRow,
    BiomarkerNutrientMappingRow,
    FoodAliasRow,
    KnowledgeSourceRow,
    ReferenceRangeRow,
    ServingSizeRow,
    SymptomRow,
)


class KnowledgeSourceImporter(DatasetImporter):
    """Dataset #10. Registers KnowledgeSource rows themselves — run
    this first so subsequent importers can link their rows to a
    real, versioned source via `knowledge_source_id`."""

    dataset_name = "knowledge_registry"

    def __init__(self, source_repo: KnowledgeSourceRepository) -> None:
        self._source_repo = source_repo
        self._reader = ReferenceDataCsvReader()

    def run(self, file_path: str, batch_size: int = 1000) -> ImportSummary:
        rows, errors = self._reader.read_and_validate(file_path, KnowledgeSourceRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(errors),
            records_failed=len(errors),
            errors=[str(e) for e in errors],
        )
        for row in rows:
            existing = self._source_repo.get_by_dataset_and_version(row.dataset_name, row.version_label)
            if existing is not None:
                summary.records_failed += 1
                summary.errors.append(
                    f"{row.dataset_name} v{row.version_label}: already registered (id={existing.id})"
                )
                continue
            self._source_repo.add(
                KnowledgeSource(
                    dataset_name=row.dataset_name,
                    publisher=row.publisher,
                    version_label=row.version_label,
                    source_url=row.source_url,
                    license=row.license,
                    retrieved_date=row.retrieved_date,
                    checksum=row.checksum,
                    notes=row.notes,
                )
            )
            summary.records_loaded += 1
        return summary


class _KnowledgeTrackedImporter(DatasetImporter):
    """
    Shared base for importers that record a KnowledgeImportBatch for
    their run. `knowledge_source_id` is optional per-row (the row
    schemas don't carry it — a CSV of, say, reference ranges doesn't
    repeat source metadata on every line) so the *batch* itself is
    what's linked to a KnowledgeSource, identified by
    (dataset_name, version_label) supplied as a run() argument.
    """

    def __init__(
        self,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        self._source_repo = source_repo
        self._batch_repo = batch_repo

    def _start_batch(self, dataset_name: str, version_label: str) -> tuple[KnowledgeImportBatch, str | None]:
        source = self._source_repo.get_by_dataset_and_version(dataset_name, version_label)
        warning = None
        if source is None:
            warning = (
                f"No registered KnowledgeSource for {dataset_name} v{version_label} — "
                "import will proceed but rows won't carry structured provenance. "
                "Register it first via the Knowledge Registry importer."
            )
        batch = self._batch_repo.add(
            KnowledgeImportBatch(
                knowledge_source_id=source.id if source else None,
                dataset_name=dataset_name,
                status="pending",
            )
        )
        return batch, warning

    def _finish_batch(self, batch: KnowledgeImportBatch, summary: ImportSummary) -> None:
        batch.rows_read = summary.records_extracted
        batch.rows_loaded = summary.records_loaded
        batch.rows_failed = summary.records_failed
        batch.status = (
            "success" if summary.records_failed == 0
            else ("partial_failure" if summary.records_loaded > 0 else "failed")
        )
        if summary.errors:
            batch.error_summary = "; ".join(summary.errors[:20])
        self._batch_repo.update(batch)


class BiomarkerCatalogImporter(_KnowledgeTrackedImporter):
    """Seeds the `blood_biomarkers` catalog. Prerequisite for the Reference
    Ranges and Biomarker->Nutrient Mapping importers (both resolve a
    biomarker *name* and refuse to create it), and for blood-report
    processing. Before this importer existed, NOTHING in the codebase could
    create a BloodBiomarker row, so those datasets could never load.

    Only the identity of the marker (name, unit, optional panel /
    description / related nutrient) comes from the file — no thresholds
    or clinical values live here (those are the Reference Ranges dataset).
    """

    dataset_name = "biomarker_catalog"

    def __init__(
        self,
        biomarker_repo: BiomarkerRepository,
        nutrient_repo: NutrientRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._biomarker_repo = biomarker_repo
        self._nutrient_repo = nutrient_repo
        self._reader = ReferenceDataCsvReader()

    def run(self, file_path: str, batch_size: int = 1000, version_label: str = "unspecified") -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        rows, row_errors = self._reader.read_and_validate(file_path, BiomarkerCatalogRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            if self._biomarker_repo.get_by_name(row.biomarker_name) is not None:
                summary.records_failed += 1
                summary.errors.append(f"biomarker '{row.biomarker_name}' already exists")
                continue
            related_nutrient_id = None
            if row.related_nutrient_name:
                nutrient = self._nutrient_repo.get_by_name(row.related_nutrient_name)
                if nutrient is None:
                    summary.records_failed += 1
                    summary.errors.append(
                        f"unknown related nutrient '{row.related_nutrient_name}' for biomarker "
                        f"'{row.biomarker_name}' - seed the Nutrient Catalog first"
                    )
                    continue
                related_nutrient_id = nutrient.id
            self._biomarker_repo.add(
                BloodBiomarker(
                    name=row.biomarker_name,
                    unit=row.unit,
                    panel=row.panel,
                    description=row.description,
                    related_nutrient_id=related_nutrient_id,
                )
            )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class ReferenceRangeImporter(_KnowledgeTrackedImporter):
    """Dataset #1: Biomarker Reference Ranges."""

    dataset_name = "biomarker_reference_ranges"

    def __init__(
        self,
        biomarker_repo: BiomarkerRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._biomarker_repo = biomarker_repo
        self._reader = ReferenceDataCsvReader()

    def run(self, file_path: str, batch_size: int = 1000, version_label: str = "unspecified") -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        rows, row_errors = self._reader.read_and_validate(file_path, ReferenceRangeRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            biomarker = self._biomarker_repo.get_by_name(row.biomarker_name)
            if biomarker is None:
                summary.records_failed += 1
                summary.errors.append(f"unknown biomarker '{row.biomarker_name}'")
                continue
            self._biomarker_repo.add_reference_range(
                ReferenceRange(
                    biomarker_id=biomarker.id,
                    gender=row.gender,
                    age_min_years=row.age_min_years,
                    age_max_years=row.age_max_years,
                    low_threshold=row.low_threshold,
                    high_threshold=row.high_threshold,
                    severely_low_threshold=row.severely_low_threshold,
                    source=row.source,
                    knowledge_source_id=batch.knowledge_source_id,
                )
            )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class BiomarkerNutrientMappingImporter(_KnowledgeTrackedImporter):
    """Dataset #2: Biomarker -> Nutrient Mapping."""

    dataset_name = "biomarker_nutrient_mapping"

    def __init__(
        self,
        biomarker_repo: BiomarkerRepository,
        nutrient_repo: NutrientRepository,
        mapping_repo: BiomarkerNutrientMappingRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._biomarker_repo = biomarker_repo
        self._nutrient_repo = nutrient_repo
        self._mapping_repo = mapping_repo
        self._reader = ReferenceDataCsvReader()

    def run(self, file_path: str, batch_size: int = 1000, version_label: str = "unspecified") -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        rows, row_errors = self._reader.read_and_validate(file_path, BiomarkerNutrientMappingRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            biomarker = self._biomarker_repo.get_by_name(row.biomarker_name)
            nutrient = self._nutrient_repo.get_by_name(row.nutrient_name)
            if biomarker is None or nutrient is None:
                summary.records_failed += 1
                missing = row.biomarker_name if biomarker is None else row.nutrient_name
                summary.errors.append(f"unknown entity '{missing}'")
                continue
            self._mapping_repo.add(
                BiomarkerNutrientMapping(
                    biomarker_id=biomarker.id,
                    nutrient_id=nutrient.id,
                    direction=row.direction,
                    inference_strength=row.inference_strength,
                    rationale=row.rationale,
                    source=row.source,
                    knowledge_source_id=batch.knowledge_source_id,
                )
            )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class SymptomImporter(_KnowledgeTrackedImporter):
    """Datasets #6 and #7: Deficiency Symptoms and Toxicity (Excess)
    Symptoms — identical row shape and logic, parameterized by which
    ORM model/repository method to load into."""

    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        symptom_repo: NutrientSymptomRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
        is_deficiency: bool,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._nutrient_repo = nutrient_repo
        self._symptom_repo = symptom_repo
        self._reader = ReferenceDataCsvReader()
        self._is_deficiency = is_deficiency
        self.dataset_name = "deficiency_symptoms" if is_deficiency else "toxicity_symptoms"

    def run(self, file_path: str, batch_size: int = 1000, version_label: str = "unspecified") -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        rows, row_errors = self._reader.read_and_validate(file_path, SymptomRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            nutrient = self._nutrient_repo.get_by_name(row.nutrient_name)
            if nutrient is None:
                summary.records_failed += 1
                summary.errors.append(f"unknown nutrient '{row.nutrient_name}'")
                continue

            common_kwargs = dict(
                nutrient_id=nutrient.id,
                symptom=row.symptom,
                severity=row.severity,
                description=row.description,
                source=row.source,
                knowledge_source_id=batch.knowledge_source_id,
            )
            if self._is_deficiency:
                self._symptom_repo.add_deficiency_symptom(DeficiencySymptom(**common_kwargs))
            else:
                self._symptom_repo.add_excess_symptom(ExcessSymptom(**common_kwargs))
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class ServingSizeImporter(_KnowledgeTrackedImporter):
    """Dataset #3: Serving Size Database (standalone import, separate
    from serving sizes bundled inside the USDA food-composition ETL)."""

    dataset_name = "serving_sizes"

    def __init__(
        self,
        food_repo: FoodRepository,
        serving_size_repo: ServingSizeRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._food_repo = food_repo
        self._serving_size_repo = serving_size_repo
        self._reader = ReferenceDataCsvReader()

    def run(self, file_path: str, batch_size: int = 1000, version_label: str = "unspecified") -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        rows, row_errors = self._reader.read_and_validate(file_path, ServingSizeRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            food = self._food_repo.get_by_name(row.food_name)
            if food is None:
                summary.records_failed += 1
                summary.errors.append(f"unknown food '{row.food_name}'")
                continue
            self._serving_size_repo.add(
                ServingSize(
                    food_id=food.id,
                    description=row.description,
                    unit_type=row.unit_type,
                    gram_weight=row.gram_weight,
                    is_default=row.is_default,
                    source=row.source,
                    knowledge_source_id=batch.knowledge_source_id,
                )
            )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary


class FoodAliasImporter(_KnowledgeTrackedImporter):
    """Dataset #9: Food Aliases."""

    dataset_name = "food_aliases"

    def __init__(
        self,
        food_repo: FoodRepository,
        alias_repo: FoodAliasRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._food_repo = food_repo
        self._alias_repo = alias_repo
        self._reader = ReferenceDataCsvReader()

    def run(self, file_path: str, batch_size: int = 1000, version_label: str = "unspecified") -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        rows, row_errors = self._reader.read_and_validate(file_path, FoodAliasRow)
        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            food = self._food_repo.get_by_name(row.food_name)
            if food is None:
                summary.records_failed += 1
                summary.errors.append(f"unknown food '{row.food_name}'")
                continue
            existing = self._alias_repo.get_by_alias_name(row.alias_name)
            if existing is not None:
                summary.records_failed += 1
                summary.errors.append(f"alias '{row.alias_name}' already registered")
                continue
            self._alias_repo.add(
                FoodAlias(
                    food_id=food.id,
                    alias_name=row.alias_name,
                    alias_type=row.alias_type,
                    language_code=row.language_code,
                    region_code=row.region_code,
                    source=row.source,
                    knowledge_source_id=batch.knowledge_source_id,
                )
            )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary
