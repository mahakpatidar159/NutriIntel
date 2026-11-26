"""Wraps POST /meal-plans, GET /meal-plans/{id}, GET /meal-plans exactly."""
from api import client


def generate_meal_plan(
    user_id: str,
    recommendations: list[dict],
    serving_breakdowns: list[dict],
    start_date: str,
    duration_days: int = 7,
    medical_conditions: list[str] | None = None,
) -> dict:
    """
    recommendations: output of /recommendations/*, passed through as-is.
    serving_breakdowns: output of /serving-sizes/calculate, passed through as-is.
    medical_conditions: MedicalCondition catalog names (e.g. "Chronic Kidney
    Disease") — NOTE this is a *different* identifier space from
    UserNutritionContext.medical_conditions (DietaryTag-based), a known
    backend inconsistency documented in meal_plans.py.
    Returns MealPlanDTO.
    """
    body = {
        "user_id": user_id,
        "recommendations": recommendations,
        "serving_breakdowns": serving_breakdowns,
        "start_date": start_date,
        "duration_days": duration_days,
        "medical_conditions": medical_conditions or [],
    }
    return client.post("/meal-plans", json_body=body)


def get_meal_plan(meal_plan_id: str) -> dict:
    """Returns the persisted plan's stored fields only — no reasons/
    nutrient_contribution/household_measure (those live only in the
    generation response, per meal_plans.py's docstring)."""
    return client.get(f"/meal-plans/{meal_plan_id}")


def list_meal_plans(user_id: str, limit: int = 20, offset: int = 0) -> list[dict]:
    """Returns summary list (meal_plan_id, start_date, duration_days, status)."""
    return client.get("/meal-plans", params={"user_id": user_id, "limit": limit, "offset": offset})
