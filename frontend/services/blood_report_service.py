"""Wraps the /blood-reports endpoints. All of them require login; the backend
takes the user from the access token (api/client.py attaches it), so no
user_id is ever sent."""
from api import client


def submit_blood_report(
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


def list_blood_reports(limit: int = 50) -> list[dict]:
    """The signed-in user's saved reports, newest first (BloodReportSummaryDTO:
    blood_report_id, report_date, source_label, notes, gender, age_years,
    entry_count, resolved_count)."""
    return client.get("/blood-reports", params={"limit": limit})


def get_blood_report(report_id: str, gender: str | None = None, age_years: int | None = None) -> dict:
    """Returns BloodReportProcessingResultDTO for one of the user's own
    reports. gender/age_years are only needed for reports saved before the
    backend started storing them; otherwise the stored values are used."""
    params = {}
    if gender:
        params["gender"] = gender
    if age_years is not None:
        params["age_years"] = age_years
    return client.get(f"/blood-reports/{report_id}", params=params or None)
