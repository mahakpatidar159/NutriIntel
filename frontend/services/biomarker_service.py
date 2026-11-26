"""Wraps POST /biomarkers/{id}/classify and POST /biomarker-interpretation exactly.

Note (documented in the backend audit): there is no endpoint to list
or search the biomarker catalog, so a biomarker_id can only be
obtained from a prior blood-report submission's resolved entries
(BloodReportEntryResultDTO.biomarker_id) or classification results —
never browsed cold. The frontend relies on session state accumulated
from blood report submissions for this.
"""
from api import client


def classify_biomarker(biomarker_id: str, value: float, gender: str, age_years: int) -> dict:
    """Returns BiomarkerClassificationDTO for a single ad-hoc value."""
    return client.post(
        f"/biomarkers/{biomarker_id}/classify",
        json_body={"value": value, "gender": gender, "age_years": age_years},
    )


def interpret_biomarkers(readings: list[dict], gender: str, age_years: int) -> dict:
    """
    readings: list of {"biomarker_id": str, "value": float} (BiomarkerReading).
    Returns {"classifications": [...], "nutrient_signals": [...]} (InterpretResponse).
    Standalone, non-persisting version of what POST /blood-reports also
    returns as a side effect — useful for a quick re-check without
    creating a new stored blood report.
    """
    return client.post(
        "/biomarker-interpretation",
        json_body={"readings": readings, "gender": gender, "age_years": age_years},
    )
