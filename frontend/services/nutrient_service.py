"""Wraps GET /nutrients, GET /nutrients/{id}, GET /nutrients/{id}/profile exactly."""
from api import client


def list_nutrients(limit: int = 100, offset: int = 0) -> list[dict]:
    """Returns list[NutrientDTO]."""
    return client.get("/nutrients", params={"limit": limit, "offset": offset})


def get_nutrient(nutrient_id: str) -> dict:
    """Returns NutrientDTO."""
    return client.get(f"/nutrients/{nutrient_id}")


def get_nutrient_profile(nutrient_id: str, gender: str, age_years: int) -> dict:
    """Returns NutrientProfileDTO: RDA/UL/symptoms/bioavailability/top food sources/references."""
    return client.get(
        f"/nutrients/{nutrient_id}/profile",
        params={"gender": gender, "age_years": age_years},
    )
