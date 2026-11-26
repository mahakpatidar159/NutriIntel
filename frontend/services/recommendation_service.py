"""Wraps POST /recommendations/from-biomarkers and POST /recommendations/from-priorities exactly."""
from api import client


def recommend_from_biomarkers(
    readings: list[dict],
    gender: str,
    age_years: int,
    candidate_food_ids: list[str],
    context: dict | None = None,
    top_n: int = 20,
) -> list[dict]:
    """
    readings: list[BiomarkerReading] {"biomarker_id", "value"}
    context: optional UserNutritionContext override (allergies, pregnancy, etc.)
    Returns list[FoodRecommendation].
    """
    body = {
        "readings": readings,
        "gender": gender,
        "age_years": age_years,
        "candidate_food_ids": candidate_food_ids,
        "top_n": top_n,
    }
    if context:
        body["context"] = context
    return client.post("/recommendations/from-biomarkers", json_body=body)


def recommend_with_explicit_priorities(
    context: dict,
    candidate_food_ids: list[str],
    top_n: int = 20,
) -> list[dict]:
    """
    context: full UserNutritionContext (required, includes nutrient_priorities).
    Returns list[FoodRecommendation]. Used for re-ranking after the user
    tweaks preferences, without re-running biomarker interpretation.
    """
    body = {
        "context": context,
        "candidate_food_ids": candidate_food_ids,
        "top_n": top_n,
    }
    return client.post("/recommendations/from-priorities", json_body=body)
