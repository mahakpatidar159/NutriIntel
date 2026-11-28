"""Wraps POST /progress and GET /progress/trends. Both require login; the backend
takes the user from the access token, so no user_id is sent."""
from api import client


def record_progress_value(biomarker_id: str, value: float, recorded_at: str) -> dict:
    """Returns ProgressRecordDTO. Records one data point; does not itself
    interpret/classify it (classification only happens on read)."""
    body = {
        "biomarker_id": biomarker_id,
        "value": value,
        "recorded_at": recorded_at,
    }
    return client.post("/progress", json_body=body)


def get_progress_trends(gender: str, age_years: int, biomarker_id: str | None = None) -> list[dict]:
    """Returns list[BiomarkerTrendDTO], each with full point history and a
    computed trend_direction. gender/age_years required (demographic-dependent,
    computed fresh on every read, never persisted)."""
    params = {"gender": gender, "age_years": age_years}
    if biomarker_id:
        params["biomarker_id"] = biomarker_id
    return client.get("/progress/trends", params=params)
