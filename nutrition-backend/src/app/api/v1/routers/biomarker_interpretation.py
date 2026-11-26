from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_biomarker_service, get_nutrient_signal_mapper
from app.services.dto import BiomarkerClassificationDTO
from app.services.nutrition_intelligence.biomarker_interpreter import BiomarkerInterpreter
from app.services.nutrition_intelligence.dto import BiomarkerReading, NutrientSignal
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper

router = APIRouter(prefix="/biomarker-interpretation", tags=["Nutrition Intelligence"])


class InterpretRequest(BaseModel):
    readings: list[BiomarkerReading]
    gender: str = Field(pattern="^(male|female)$")
    age_years: int = Field(ge=0, le=130)


class InterpretResponse(BaseModel):
    classifications: list[BiomarkerClassificationDTO]
    nutrient_signals: list[NutrientSignal]


@router.post("", response_model=InterpretResponse)
def interpret_biomarkers(
    body: InterpretRequest,
    biomarker_service=Depends(get_biomarker_service),
    signal_mapper: NutrientSignalMapper = Depends(get_nutrient_signal_mapper),
):
    """
    Task 1 + Task 2 combined: classifies each reading against its
    reference range (Normal / Borderline / Low / Severely Low — never
    a diagnosis), then maps the abnormal ones onto nutrient signals
    via the Biomarker->Nutrient mapping table.
    """
    interpreter = BiomarkerInterpreter(biomarker_service)
    classifications = interpreter.interpret_batch(body.readings, body.gender, body.age_years)
    abnormal = interpreter.filter_abnormal(classifications)
    signals = signal_mapper.map_to_nutrient_signals(abnormal)
    return InterpretResponse(classifications=classifications, nutrient_signals=signals)
