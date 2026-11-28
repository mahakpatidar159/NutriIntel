"""HTTP-level auth/ownership tests for the meal-plan, progress, recommendation
and serving-size routes (added in the Phase 0 authorization fix).

Before the fix: meal plans and progress took `user_id` from the request, with
no login check at all (any caller could create/read/list anyone's data), and
recommendations / serving-sizes needed no login. The service tests can't see
that — it lives in the routes — so these drive the real FastAPI app with the
DB-touching services/repos replaced by fakes and the real `get_current_user`
used for the unauthenticated cases.
"""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.deps import (
    get_current_user,
    get_meal_plan_repository,
    get_meal_planner_service,
    get_progress_tracking_service,
    get_recommendation_service,
    get_serving_size_service,
)
from app.main import app
from app.services.auth.dto import UserDTO
from app.services.meal_planner.dto import MealPlanDTO

ME = UserDTO(id=uuid.uuid4(), email="me@example.com", display_name="Me", is_active=True, is_admin=False)
OTHER = uuid.uuid4()
FOOD, NUTRIENT, BIOMARKER = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())

RECOMMENDATION = {
    "food_id": FOOD, "food_name": "Lentils", "score": 0.5,
    "reasons": [{"type": "nutrient_match", "nutrient_id": NUTRIENT, "message": "Good source", "score_contribution": 0.5}],
    "confidence": {"overall": 0.8, "data_completeness": 1.0, "signal_strength": 0.9, "interaction_data_availability": 0.5},
}
BREAKDOWN = {
    "food_id": FOOD, "food_name": "Lentils", "target_nutrient_id": NUTRIENT, "required_grams": 100.0, "rounded_grams": 100.0,
    "capped_by_upper_limit": False, "calculation_summary": "100 g supplies 7 mg",
    "nutrient_contribution": {
        "nutrient_id": NUTRIENT, "nutrient_name": "Iron", "unit": "mg", "amount_per_100g": 7.0,
        "required_amount": 18.0, "supplied_amount": 7.0, "contribution_percent": 38.9,
    },
}
MEAL_PLAN_BODY = {
    "recommendations": [RECOMMENDATION], "serving_breakdowns": [BREAKDOWN],
    "start_date": "2026-12-01", "duration_days": 7,
}


class FakeMealPlanner:
    def __init__(self):
        self.user_ids = []

    def generate_meal_plan(self, user_id, **kwargs):
        self.user_ids.append(user_id)
        return MealPlanDTO(
            meal_plan_id=uuid.uuid4(), user_id=user_id, start_date=date(2026, 12, 1),
            duration_days=7, status="draft", items=[], excluded=[],
        )


class FakeMealPlanRepo:
    def __init__(self):
        self.mine = SimpleNamespace(id=uuid.uuid4(), user_id=ME.id, start_date=date(2026, 12, 1),
                                    duration_days=7, status="draft", items=[])
        self.theirs = SimpleNamespace(id=uuid.uuid4(), user_id=OTHER, start_date=date(2026, 12, 1),
                                      duration_days=7, status="draft", items=[])
        self.listed_for = None

    def get_by_id(self, plan_id):
        return {self.mine.id: self.mine, self.theirs.id: self.theirs}.get(plan_id)

    def list_for_user(self, user_id, limit=20, offset=0):
        self.listed_for = user_id
        return [p for p in (self.mine, self.theirs) if p.user_id == user_id]


class FakeProgress:
    def __init__(self):
        self.calls = []

    def record_value(self, user_id, biomarker_id, value, recorded_at):
        self.calls.append(("record", user_id))
        return {"id": uuid.uuid4(), "user_id": user_id, "biomarker_id": biomarker_id, "value": value, "recorded_at": recorded_at}

    def get_trends(self, user_id, gender, age_years, biomarker_id=None):
        self.calls.append(("trends", user_id))
        return []


@pytest.fixture
def client():
    app.dependency_overrides.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def authed(client):
    planner, repo, progress = FakeMealPlanner(), FakeMealPlanRepo(), FakeProgress()
    app.dependency_overrides[get_current_user] = lambda: ME
    app.dependency_overrides[get_meal_planner_service] = lambda: planner
    app.dependency_overrides[get_meal_plan_repository] = lambda: repo
    app.dependency_overrides[get_progress_tracking_service] = lambda: progress
    return client, planner, repo, progress


# ---- no token -> rejected, for every route in scope ----
@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/v1/meal-plans", {}),
    ("get", "/api/v1/meal-plans", None),
    ("get", f"/api/v1/meal-plans/{uuid.uuid4()}", None),
    ("post", "/api/v1/progress", {}),
    ("get", "/api/v1/progress/trends?gender=female&age_years=30", None),
    ("get", f"/api/v1/progress/{uuid.uuid4()}/trends?gender=female&age_years=30", None),
    ("post", "/api/v1/recommendations/from-biomarkers", {}),
    ("post", "/api/v1/recommendations/from-priorities", {}),
    ("post", "/api/v1/serving-sizes/calculate", {}),
])
def test_routes_reject_requests_without_a_token(client, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    assert getattr(client, method)(path, **kwargs).status_code in (401, 403)


# ---- meal plans ----
def test_meal_plan_is_created_for_the_logged_in_user_not_the_body(authed):
    client, planner, _, _ = authed
    response = client.post("/api/v1/meal-plans", json={**MEAL_PLAN_BODY, "user_id": str(OTHER)})
    assert response.status_code == 200, response.text
    assert planner.user_ids == [ME.id]


def test_a_user_cannot_read_another_users_meal_plan(authed):
    client, _, repo, _ = authed
    assert client.get(f"/api/v1/meal-plans/{repo.mine.id}").status_code == 200
    assert client.get(f"/api/v1/meal-plans/{repo.theirs.id}").status_code == 404
    assert client.get(f"/api/v1/meal-plans/{uuid.uuid4()}").status_code == 404


def test_meal_plan_list_is_scoped_to_the_caller_even_if_user_id_is_passed(authed):
    client, _, repo, _ = authed
    response = client.get("/api/v1/meal-plans", params={"user_id": str(OTHER)})
    assert response.status_code == 200
    assert repo.listed_for == ME.id
    assert [p["meal_plan_id"] for p in response.json()] == [str(repo.mine.id)]


# ---- progress ----
def test_progress_is_recorded_for_the_logged_in_user_not_the_body(authed):
    client, _, _, progress = authed
    response = client.post("/api/v1/progress", json={
        "user_id": str(OTHER), "biomarker_id": BIOMARKER, "value": 12.5, "recorded_at": "2026-11-26"})
    assert response.status_code == 200, response.text
    assert progress.calls == [("record", ME.id)]


def test_my_trends_use_the_logged_in_user(authed):
    client, _, _, progress = authed
    assert client.get("/api/v1/progress/trends", params={"gender": "female", "age_years": 30}).status_code == 200
    assert progress.calls == [("trends", ME.id)]


def test_legacy_trends_path_only_accepts_your_own_user_id(authed):
    client, _, _, progress = authed
    params = {"gender": "female", "age_years": 30}
    assert client.get(f"/api/v1/progress/{ME.id}/trends", params=params).status_code == 200
    assert client.get(f"/api/v1/progress/{OTHER}/trends", params=params).status_code == 404
    assert progress.calls == [("trends", ME.id)]  # the other user's data was never queried
