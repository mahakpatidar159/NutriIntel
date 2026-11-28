"""HTTP-level tests for the blood-report routes (added with the auth fix).

Before the fix these routes had NO authentication: anyone could POST a report
for any user_id and read any report by ID (reproduced live, no token needed).
The service tests can't catch that — it lives in the routes — so these drive
the real FastAPI app. The DB-touching service is replaced by a fake; the
real `get_current_user` is exercised for the unauthenticated cases.
"""
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_blood_report_service, get_current_user
from app.main import app
from app.services.auth.dto import UserDTO
from app.services.blood_report_dto import BloodReportProcessingResultDTO, BloodReportSummaryDTO

ME = UserDTO(id=uuid.uuid4(), email="me@example.com", display_name="Me", is_active=True, is_admin=False)
BODY = {
    "gender": "female", "age_years": 30, "report_date": "2026-07-01",
    "entries": [{"raw_biomarker_name": "Ferritin", "value": 8, "unit": "ng/mL"}],
}


class FakeService:
    def __init__(self):
        self.calls = []
        self.get_result = "unset"

    def process_report(self, **kwargs):
        self.calls.append(("process", kwargs))
        return BloodReportProcessingResultDTO(
            blood_report_id=uuid.uuid4(), report_date=date(2026, 7, 1),
            entries=[], classifications=[], nutrient_signals=[],
        )

    def list_reports(self, user_id, limit=50, offset=0):
        self.calls.append(("list", user_id))
        return [BloodReportSummaryDTO(
            blood_report_id=uuid.uuid4(), report_date=date(2026, 7, 1), source_label=None,
            notes=None, gender="female", age_years=30, entry_count=1, resolved_count=1,
        )]

    def get_report(self, report_id, user_id, gender=None, age_years=None):
        self.calls.append(("get", user_id, gender, age_years))
        if isinstance(self.get_result, Exception):
            raise self.get_result
        return self.get_result


@pytest.fixture
def client():
    app.dependency_overrides.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def authed(client):
    service = FakeService()
    app.dependency_overrides[get_current_user] = lambda: ME
    app.dependency_overrides[get_blood_report_service] = lambda: service
    return client, service


@pytest.mark.parametrize("method,path", [
    ("post", "/api/v1/blood-reports"),
    ("get", "/api/v1/blood-reports"),
    ("get", f"/api/v1/blood-reports/{uuid.uuid4()}"),
])
def test_routes_reject_requests_without_a_token(client, method, path):
    kwargs = {"json": BODY} if method == "post" else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code in (401, 403)


def test_submit_attributes_the_report_to_the_logged_in_user_not_the_body(authed):
    client, service = authed
    someone_else = str(uuid.uuid4())
    response = client.post("/api/v1/blood-reports", json={**BODY, "user_id": someone_else})
    assert response.status_code == 200
    _, kwargs = service.calls[0]
    assert kwargs["user_id"] == ME.id            # from the token
    assert str(kwargs["user_id"]) != someone_else  # the body's claim is ignored


def test_list_returns_history_for_the_logged_in_user(authed):
    client, service = authed
    response = client.get("/api/v1/blood-reports")
    assert response.status_code == 200
    assert response.json()[0]["entry_count"] == 1
    assert service.calls[0] == ("list", ME.id)


def test_get_passes_the_logged_in_user_and_404s_when_not_found_or_not_owned(authed):
    client, service = authed
    service.get_result = None
    response = client.get(f"/api/v1/blood-reports/{uuid.uuid4()}")
    assert response.status_code == 404
    assert service.calls[0][1] == ME.id


def test_get_returns_422_when_demographics_are_needed_but_missing(authed):
    client, service = authed
    service.get_result = ValueError("this report has no stored gender/age")
    response = client.get(f"/api/v1/blood-reports/{uuid.uuid4()}")
    assert response.status_code == 422
    assert "no stored gender/age" in response.json()["detail"]
