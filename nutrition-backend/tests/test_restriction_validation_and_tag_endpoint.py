"""Unsupported restriction names must be rejected (they would silently filter
nothing, i.e. look safe while not being safe), and the tag-derivation endpoint
must be admin-only. Added with the dietary-tag work."""
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import get_current_user
from app.main import app
from app.services.auth.dto import UserDTO
from app.services.nutrition_intelligence.dto import UserNutritionContext


def ctx(**kw):
    return UserNutritionContext(gender="female", age_years=30, **kw)


def test_supported_names_are_accepted_and_normalised():
    c = ctx(allergen_tags=["Tree Nut", " PEANUT "], lifestyle_restrictions=["Vegetarian"])
    assert c.allergen_tags == ["tree_nut", "peanut"]
    assert c.lifestyle_restrictions == ["vegetarian"]


@pytest.mark.parametrize("field,value", [
    ("allergen_tags", ["cheese"]),
    ("allergen_tags", ["peanut", "kiwi"]),
    ("lifestyle_restrictions", ["jain"]),       # not supported yet: must not silently pass
    ("lifestyle_restrictions", ["pescatarian"]),
])
def test_unsupported_names_are_rejected_with_the_supported_list(field, value):
    with pytest.raises(ValidationError, match="supported"):
        ctx(**{field: value})


def test_empty_restrictions_are_fine():
    assert ctx().allergen_tags == [] and ctx().lifestyle_restrictions == []


def _user(is_admin):
    return UserDTO(id=uuid.uuid4(), email="u@example.com", display_name="U", is_active=True, is_admin=is_admin)


def test_derive_tags_endpoint_rejects_no_token_and_non_admins():
    app.dependency_overrides.clear()
    client = TestClient(app)
    assert client.post("/api/v1/knowledge-ingestion/dietary-tags/derive").status_code in (401, 403)
    app.dependency_overrides[get_current_user] = lambda: _user(False)
    try:
        assert client.post("/api/v1/knowledge-ingestion/dietary-tags/derive").status_code == 403
    finally:
        app.dependency_overrides.clear()
