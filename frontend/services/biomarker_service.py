"""Wraps GET /biomarkers (the catalog), POST /biomarkers/{id}/classify and POST /biomarker-interpretation.

GET /biomarkers was added later: before it existed a biomarker_id could only be learned from
a blood report opened in the current browser session, so the Progress page was empty after
every refresh or restart."""
from api import client


def list_biomarkers() -> list[dict]:
    """The biomarker catalog: [{id, name, unit, panel, description}]."""
    return client.get("/biomarkers")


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
