"""Wraps GET /foods, GET /foods/{id}, GET /foods/category/{id} exactly.

Note (documented in the backend audit): there is no endpoint to list
all foods or all categories unfiltered. `search_foods` requires a
minimum 2-character query, and `list_foods_by_category` requires a
category UUID the frontend has no way to discover on its own. The
frontend therefore only exposes keyword search for building candidate
food lists.
"""
from api import client


def search_foods(query: str, limit: int = 20, offset: int = 0) -> list[dict]:
    """Returns list[FoodDTO]. `query` must be >= 2 chars (backend-enforced)."""
    return client.get("/foods", params={"q": query, "limit": limit, "offset": offset})


def get_food_detail(food_id: str) -> dict:
    """Returns FoodDetailDTO (FoodDTO + nutrients: list[NutrientAmountDTO])."""
    return client.get(f"/foods/{food_id}")


def list_foods_by_category(category_id: str, limit: int = 20, offset: int = 0) -> list[dict]:
    """Returns list[FoodDTO]. Requires a category UUID obtained elsewhere."""
    return client.get(f"/foods/category/{category_id}", params={"limit": limit, "offset": offset})
