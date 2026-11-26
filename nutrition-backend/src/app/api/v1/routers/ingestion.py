"""
Operator-facing endpoints to trigger dataset imports. Internal/admin
use only — not part of the consumer-facing API surface. Gated behind
`require_admin` (Phase 8) at the router level, so every endpoint here
requires a valid access token from an `is_admin` user; unauthenticated
or non-admin requests get FastAPI's standard 401/403 before any
handler in this file runs.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.database import get_db
from app.infrastructure.db.repositories.food_repository_impl import SqlAlchemyFoodRepository
from app.infrastructure.db.repositories.nutrient_repository_impl import (
    SqlAlchemyFoodNutrientRepository,
    SqlAlchemyNutrientRepository,
)
from app.infrastructure.ingestion.job_runner import run_import_job
from app.infrastructure.ingestion.loader import RepositoryBackedLoader
from app.infrastructure.ingestion.registry import DATASET_IMPORTERS

router = APIRouter(
    prefix="/ingestion",
    tags=["Data Ingestion (internal)"],
    dependencies=[Depends(require_admin)],
)


@router.post("/{dataset_name}/import")
def trigger_import(
    dataset_name: str,
    file_path: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    importer_cls = DATASET_IMPORTERS.get(dataset_name)
    if importer_cls is None:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_name}'")

    loader = RepositoryBackedLoader(
        food_repo=SqlAlchemyFoodRepository(db),
        nutrient_repo=SqlAlchemyNutrientRepository(db),
        food_nutrient_repo=SqlAlchemyFoodNutrientRepository(db),
    )
    importer = importer_cls(loader)
    background_tasks.add_task(run_import_job, importer, file_path)
    return {"status": "accepted", "dataset": dataset_name, "file_path": file_path}


@router.get("/datasets")
def list_supported_datasets():
    return {"datasets": list(DATASET_IMPORTERS.keys())}
