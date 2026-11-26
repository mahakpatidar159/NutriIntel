"""Wraps POST /serving-sizes/calculate exactly."""
from api import client


def calculate_servings(
    gender: str,
    age_years: int,
    recommendations: list[dict],
    nutrient_priorities: list[dict],
) -> list[dict]:
    """
    recommendations: output of /recommendations/from-biomarkers or from-priorities, passed through as-is.
    nutrient_priorities: the same priorities used to generate recommendations
    (only "increase"-direction entries are sized — "limit" ones are silently skipped).
    Returns list[ServingSizeBreakdown].
    """
    body = {
        "gender": gender,
        "age_years": age_years,
        "recommendations": recommendations,
        "nutrient_priorities": nutrient_priorities,
    }
    return client.post("/serving-sizes/calculate", json_body=body)
