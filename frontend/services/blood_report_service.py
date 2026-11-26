"""Wraps POST /blood-reports and GET /blood-reports/{id} exactly."""
from api import client


def submit_blood_report(
    user_id: str,
    gender: str,
    age_years: int,
    report_date: str,
    entries: list[dict],
    source_label: str | None = None,
    notes: str | None = None,
) -> dict:
    """
    entries: list of RawBiomarkerEntryDTO -> {"raw_biomarker_name": str, "value": float, "unit": str|None}
    Returns BloodReportProcessingResultDTO: blood_report_id, report_date,
    entries (resolution status per line), classifications, nutrient_signals.
    """
    body = {
        "user_id": user_id,
        "gender": gender,
        "age_years": age_years,
        "report_date": report_date,
        "entries": entries,
    }
    if source_label:
        body["source_label"] = source_label
    if notes:
        body["notes"] = notes
    return client.post("/blood-reports", json_body=body)


def get_blood_report(report_id: str, gender: str, age_years: int) -> dict:
    """Returns BloodReportProcessingResultDTO. gender/age_years required
    because classification is demographic-dependent and never persisted."""
    return client.get(f"/blood-reports/{report_id}", params={"gender": gender, "age_years": age_years})
