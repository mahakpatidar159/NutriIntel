"""Wraps POST /progress and GET /progress/{user_id}/trends exactly."""
from api import client


def record_progress_value(user_id: str, biomarker_id: str, value: float, recorded_at: str) -> dict:
    """Returns ProgressRecordDTO. Records one data point; does not itself
    interpret/classify it (classification only happens on read)."""
    body = {
        "user_id": user_id,
        "biomarker_id": biomarker_id,
        "value": value,
        "recorded_at": recorded_at,
    }
    return client.post("/progress", json_body=body)


def get_progress_trends(user_id: str, gender: str, age_years: int, biomarker_id: str | None = None) -> list[dict]:
    """Returns list[BiomarkerTrendDTO], each with full point history and a
    computed trend_direction. gender/age_years required (demographic-dependent,
    computed fresh on every read, never persisted)."""
    params = {"gender": gender, "age_years": age_years}
    if biomarker_id:
        params["biomarker_id"] = biomarker_id
    return client.get(f"/progress/{user_id}/trends", params=params)
