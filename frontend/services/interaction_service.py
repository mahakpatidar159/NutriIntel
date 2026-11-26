"""Wraps GET /interactions/nutrients/{id} exactly."""
from api import client


def get_nutrient_interactions(nutrient_id: str) -> list[dict]:
    """Returns list[InteractionDTO]: all known synergistic/antagonistic
    interactions (nutrient-nutrient and nutrient-substance/drug) affecting this nutrient."""
    return client.get(f"/interactions/nutrients/{nutrient_id}")
