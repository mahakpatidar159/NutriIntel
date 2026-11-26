"""Wraps POST /auth/register, POST /auth/login, GET /auth/me exactly."""
from api import client


def register(email: str, password: str, display_name: str | None = None) -> dict:
    """Returns UserDTO. Does NOT log in — mirrors backend's deliberate
    separation of register vs login (see auth.py docstring)."""
    body = {"email": email, "password": password}
    if display_name:
        body["display_name"] = display_name
    return client.post("/auth/register", json_body=body, auth=False)


def login(email: str, password: str) -> dict:
    """Returns TokenDTO: access_token, token_type, expires_in."""
    return client.post("/auth/login", json_body={"email": email, "password": password}, auth=False)


def get_me() -> dict:
    """Returns UserDTO for the current bearer token."""
    return client.get("/auth/me")
