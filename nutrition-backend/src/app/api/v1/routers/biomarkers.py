from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_biomarker_service
from app.services.biomarker_service import (
    BiomarkerNotFoundError,
    BiomarkerService,
    ReferenceRangeNotFoundError,
)
from app.services.dto import BiomarkerClassificationDTO, BiomarkerDTO

router = APIRouter(prefix="/biomarkers", tags=["Biomarkers"])


class ClassifyBiomarkerRequest(BaseModel):
    value: float
    gender: str = Field(pattern="^(male|female)$")
    age_years: int = Field(ge=0, le=130)


@router.get("", response_model=list[BiomarkerDTO])
def list_biomarkers(service: BiomarkerService = Depends(get_biomarker_service)):
    """The biomarker catalog (reference data, public like /foods and /nutrients)."""
    return service.list_biomarkers()


@router.post("/{biomarker_id}/classify", response_model=BiomarkerClassificationDTO)
def classify_biomarker(
    biomarker_id: UUID,
    body: ClassifyBiomarkerRequest,
    service: BiomarkerService = Depends(get_biomarker_service),
):
    try:
        return service.classify_value(biomarker_id, body.value, body.gender, body.age_years)
    except BiomarkerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ReferenceRangeNotFoundError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
