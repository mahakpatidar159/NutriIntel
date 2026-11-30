"""
Operator-facing endpoints to trigger Scientific Knowledge Base
imports. Separate from api/v1/routers/ingestion.py (the food-
composition USDA/IFCT/WHO/NIH importers) because these datasets need
per-dataset repository wiring rather than one shared Loader — see
api/deps.py. Internal/admin use, same as the food-composition
ingestion endpoints. Gated behind `require_admin` (Phase 8) at the
router level, so every endpoint here requires a valid access token
from an `is_admin` user.
"""
from dataclasses import asdict

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel

from app.api.deps import (
    get_biomarker_catalog_importer,
    get_dietary_tag_seeder,
    get_import_batch_repository,
    get_biomarker_nutrient_mapping_importer,
    get_deficiency_symptom_importer,
    get_food_alias_importer,
    get_food_interaction_source_importer,
    get_icmr_rda_importer,
    get_icmr_upper_limit_importer,
    get_ifct_loader,
    get_knowledge_source_importer,
    get_nutrient_catalog_importer,
    get_reference_range_importer,
    get_serving_size_importer,
    get_toxicity_symptom_importer,
    get_wide_deficiency_symptom_importer,
    get_wide_food_alias_importer,
    get_wide_toxicity_symptom_importer,
    require_admin,
)
from app.infrastructure.db.repositories.knowledge_registry_repository_impl import (
    SqlAlchemyKnowledgeImportBatchRepository,
)
from app.infrastructure.ingestion.ifct.importer import IfctImporter
from app.infrastructure.ingestion.dietary_tags.seeder import DietaryTagSeeder
from app.infrastructure.ingestion.job_runner import run_import_job
from app.infrastructure.ingestion.loader import RepositoryBackedLoader
from app.infrastructure.ingestion.reference_data.food_interaction_source_importer import (
    FoodInteractionSourceImporter,
)
from app.infrastructure.ingestion.reference_data.icmr_rda_ul_importer import (
    IcmrRdaImporter,
    IcmrUpperLimitImporter,
)
from app.infrastructure.ingestion.reference_data.importers import (
    BiomarkerCatalogImporter,
    BiomarkerNutrientMappingImporter,
    FoodAliasImporter,
    KnowledgeSourceImporter,
    ReferenceRangeImporter,
    ServingSizeImporter,
    SymptomImporter,
)
from app.infrastructure.ingestion.reference_data.nutrient_catalog_importer import NutrientCatalogImporter
from app.infrastructure.ingestion.reference_data.wide_food_alias_importer import WideFoodAliasImporter
from app.infrastructure.ingestion.reference_data.wide_symptom_importer import (
    WideDeficiencySymptomImporter,
    WideToxicitySymptomImporter,
)

router = APIRouter(
    prefix="/knowledge-ingestion",
    tags=["Scientific Knowledge Base (internal)"],
    dependencies=[Depends(require_admin)],
)


class ImportRequest(BaseModel):
    file_path: str
    version_label: str = "unspecified"


@router.post("/sources/import")
def import_knowledge_sources(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: KnowledgeSourceImporter = Depends(get_knowledge_source_importer),
):
    """Dataset #10. Run this first for a given dataset/version before
    importing the dataset itself, so rows can carry provenance."""
    background_tasks.add_task(run_import_job, importer, body.file_path)
    return {"status": "accepted", "dataset": "knowledge_registry", "file_path": body.file_path}


@router.post("/biomarker-catalog/import")
def import_biomarker_catalog(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: BiomarkerCatalogImporter = Depends(get_biomarker_catalog_importer),
):
    """Prerequisite seeding for biomarkers: Reference Ranges, Biomarker->
    Nutrient Mappings and blood-report processing all resolve a biomarker
    *name* and refuse to create one, so run this before them. Related
    nutrients (optional column) need the Nutrient Catalog seeded first."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "biomarker_catalog", "file_path": body.file_path}


@router.post("/reference-ranges/import")
def import_reference_ranges(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: ReferenceRangeImporter = Depends(get_reference_range_importer),
):
    """Dataset #1."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "biomarker_reference_ranges", "file_path": body.file_path}


@router.post("/biomarker-nutrient-mappings/import")
def import_biomarker_nutrient_mappings(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: BiomarkerNutrientMappingImporter = Depends(get_biomarker_nutrient_mapping_importer),
):
    """Dataset #2."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "biomarker_nutrient_mapping", "file_path": body.file_path}


@router.post("/deficiency-symptoms/import")
def import_deficiency_symptoms(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: SymptomImporter = Depends(get_deficiency_symptom_importer),
):
    """Dataset #6."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "deficiency_symptoms", "file_path": body.file_path}


@router.post("/toxicity-symptoms/import")
def import_toxicity_symptoms(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: SymptomImporter = Depends(get_toxicity_symptom_importer),
):
    """Dataset #7."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "toxicity_symptoms", "file_path": body.file_path}


@router.post("/serving-sizes/import")
def import_serving_sizes(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: ServingSizeImporter = Depends(get_serving_size_importer),
):
    """Dataset #3."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "serving_sizes", "file_path": body.file_path}


@router.post("/food-aliases/import")
def import_food_aliases(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    importer: FoodAliasImporter = Depends(get_food_alias_importer),
):
    """Dataset #9."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label)
    return {"status": "accepted", "dataset": "food_aliases", "file_path": body.file_path}


class SheetImportRequest(BaseModel):
    file_path: str
    version_label: str = "unspecified"
    sheet_name: str | None = None


def _sheet_kwargs(body: SheetImportRequest) -> dict:
    """Forward `sheet_name` only when the caller supplied one, so each
    importer's own default sheet still applies otherwise. Previously the
    field was accepted by the request model but never passed on, so a
    caller-specified sheet was silently ignored."""
    return {"sheet_name": body.sheet_name} if body.sheet_name else {}


@router.post("/nutrient-catalog/import")
def import_nutrient_catalog(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: NutrientCatalogImporter = Depends(get_nutrient_catalog_importer),
):
    """Prerequisite seeding: every other dataset resolves nutrient
    names against this catalog. Run this before anything else."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.sheet_name)
    return {"status": "accepted", "dataset": "nutrient_catalog", "file_path": body.file_path}


@router.post("/ifct-foods/import")
def import_ifct_foods(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    loader: RepositoryBackedLoader = Depends(get_ifct_loader),
):
    """Indian Food Composition Table (wide-format Excel: one row per
    food, one column per nutrient). Requires the Nutrient Catalog to
    already be seeded."""
    importer = IfctImporter(loader, sheet_name=body.sheet_name or "Master Database")
    background_tasks.add_task(run_import_job, importer, body.file_path)
    return {"status": "accepted", "dataset": "ifct", "file_path": body.file_path}


@router.post("/icmr-rda/import")
def import_icmr_rda(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: IcmrRdaImporter = Depends(get_icmr_rda_importer),
):
    """RDA values from ICMR-NIN's wide-format 'A2. RDA Summary' sheet."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label, **_sheet_kwargs(body))
    return {"status": "accepted", "dataset": "recommended_daily_allowances", "file_path": body.file_path}


@router.post("/icmr-upper-limits/import")
def import_icmr_upper_limits(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: IcmrUpperLimitImporter = Depends(get_icmr_upper_limit_importer),
):
    """Upper Limit values from ICMR-NIN's wide-format 'A6. Tolerable
    Upper Limits' sheet."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label, **_sheet_kwargs(body))
    return {"status": "accepted", "dataset": "upper_limits", "file_path": body.file_path}


@router.post("/food-interactions/import")
def import_food_interactions(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: FoodInteractionSourceImporter = Depends(get_food_interaction_source_importer),
):
    """Real-world food/nutrient interaction sheet — routes each row
    to nutrient_interactions or drug_food_interactions automatically."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label, **_sheet_kwargs(body))
    return {"status": "accepted", "dataset": "food_interactions", "file_path": body.file_path}


@router.post("/deficiency-symptoms-wide/import")
def import_deficiency_symptoms_wide(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: WideDeficiencySymptomImporter = Depends(get_wide_deficiency_symptom_importer),
):
    """Deficiency Symptoms — wide format (Mild/Moderate/Severe columns)."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label, **_sheet_kwargs(body))
    return {"status": "accepted", "dataset": "deficiency_symptoms", "file_path": body.file_path}


@router.post("/toxicity-symptoms-wide/import")
def import_toxicity_symptoms_wide(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: WideToxicitySymptomImporter = Depends(get_wide_toxicity_symptom_importer),
):
    """Toxicity Symptoms — wide format (single ungraded column)."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label, **_sheet_kwargs(body))
    return {"status": "accepted", "dataset": "toxicity_symptoms", "file_path": body.file_path}


@router.post("/food-aliases-wide/import")
def import_food_aliases_wide(
    body: SheetImportRequest,
    background_tasks: BackgroundTasks,
    importer: WideFoodAliasImporter = Depends(get_wide_food_alias_importer),
):
    """Food Aliases — wide format (one row per food, multiple
    language/regional-name columns)."""
    background_tasks.add_task(run_import_job, importer, body.file_path, 1000, body.version_label, **_sheet_kwargs(body))
    return {"status": "accepted", "dataset": "food_aliases", "file_path": body.file_path}


@router.post("/dietary-tags/derive")
def derive_dietary_tags(seeder: DietaryTagSeeder = Depends(get_dietary_tag_seeder)):
    """Tags every food with the dietary/allergen tags the safety filters need
    (vegetarian/eggetarian/vegan violations and 10 allergens), derived by
    transparent category + name rules — see infrastructure/ingestion/
    dietary_tags/rules.py for the rules and their LIMITATIONS. Run AFTER the
    IFCT foods import. Synchronous and idempotent (re-running changes
    nothing), so it returns its counts directly instead of 'accepted'."""
    return asdict(seeder.run())


@router.get("/batches")
def list_import_batches(
    limit: int = 50,
    batch_repo: SqlAlchemyKnowledgeImportBatchRepository = Depends(get_import_batch_repository),
):
    """Outcome of recent tracked imports (newest first). The import POST
    endpoints return 'accepted' immediately and run in the background, so
    this — plus the `app.ingestion` log — is how you find out whether a
    run actually loaded anything. Food-composition imports (IFCT/USDA)
    and the nutrient catalog don't create batches; check row counts."""
    return [
        {
            "id": str(b.id),
            "dataset_name": b.dataset_name,
            "knowledge_source_id": str(b.knowledge_source_id) if b.knowledge_source_id else None,
            "status": b.status,
            "rows_read": b.rows_read,
            "rows_loaded": b.rows_loaded,
            "rows_failed": b.rows_failed,
            "error_summary": b.error_summary,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in batch_repo.list_recent(max(1, min(limit, 500)))
    ]


@router.get("/datasets")
def list_knowledge_base_datasets():
    return {
        "wired": [
            "nutrient_catalog", "ifct", "knowledge_registry", "biomarker_catalog", "biomarker_reference_ranges",
            "biomarker_nutrient_mapping", "recommended_daily_allowances", "upper_limits",
            "deficiency_symptoms", "toxicity_symptoms", "serving_sizes", "food_aliases",
            "food_interactions", "drug_food_interactions (via food-interactions routing)",
        ],
        "documented_not_yet_wired": [
            "disease_nutrition_rules (no real source data provided yet)",
        ],
        "known_data_gaps": [
            "serving_sizes: real source column is free-text ('150 g cooked (~50 g raw "
            "rice)'), not a clean numeric gram_weight — needs source cleanup or a "
            "reviewed parsing step before import, not attempted automatically.",
            "food_aliases (wide importer): the two uploaded files use different food "
            "naming conventions with no shared key (0/31 exact name matches found) — "
            "needs either a shared Food Code or manually curated name mapping.",
        ],
    }
