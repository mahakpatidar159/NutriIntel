"""
Low-level HTTP client for the FastAPI backend.

Every request goes through here so that:
- the JWT Bearer token (if present in session state) is attached automatically
- non-2xx responses raise a single, predictable ApiError with the
  backend's own `detail` message surfaced to the UI
- timeouts / connection failures are turned into a friendly ApiError
  instead of an uncaught exception crashing the page

Nothing here guesses at endpoints or fields that aren't in the actual
FastAPI routers — this is transport plumbing only.
"""
from __future__ import annotations

import json
from typing import Any

import requests
import streamlit as st

from config import API_BASE_URL, REQUEST_TIMEOUT_SECONDS


class ApiError(Exception):
    """Raised for any non-2xx response or transport failure.

    `status_code` is None for pure transport failures (timeout, DNS,
    connection refused) and set to the HTTP status code otherwise.
    """

    def __init__(self, message: str, status_code: int | None = None, detail: Any = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail


def _auth_headers() -> dict:
    token = st.session_state.get("access_token")
    if token:
        return {"Authorization": f"Bearer {token}"}
    return {}


def _extract_detail(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text or f"HTTP {response.status_code}"
    if isinstance(body, dict) and "detail" in body:
        detail = body["detail"]
        if isinstance(detail, str):
            return detail
        # FastAPI/Pydantic validation errors: a list of {loc, msg, type}
        if isinstance(detail, list):
            parts = []
            for item in detail:
                loc = ".".join(str(p) for p in item.get("loc", []) if p != "body")
                msg = item.get("msg", "invalid value")
                parts.append(f"{loc}: {msg}" if loc else msg)
            return "; ".join(parts)
        return json.dumps(detail)
    return json.dumps(body)


def _request(method: str, path: str, *, params: dict | None = None,
             json_body: Any = None, auth: bool = True, files: dict | None = None,
             timeout: float | None = None) -> Any:
    url = f"{API_BASE_URL}{path}"
    headers = {"Accept": "application/json"}
    if auth:
        headers.update(_auth_headers())

    try:
        response = requests.request(
            method,
            url,
            params=params,
            json=json_body,
            files=files,
            headers=headers,
            timeout=timeout or REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.ConnectTimeout as exc:
        raise ApiError(
            f"Timed out connecting to the API at {API_BASE_URL}. "
            "Is the backend running and reachable?"
        ) from exc
    except requests.exceptions.ConnectionError as exc:
        raise ApiError(
            f"Could not reach the API at {API_BASE_URL}. "
            "Is the backend running and is NUTRITION_API_BASE_URL correct?"
        ) from exc
    except requests.exceptions.Timeout as exc:
        raise ApiError("The request timed out. Please try again.") from exc
    except requests.exceptions.RequestException as exc:
        raise ApiError(f"Network error: {exc}") from exc

    if response.status_code >= 400:
        detail = _extract_detail(response)
        raise ApiError(detail, status_code=response.status_code, detail=detail)

    if response.status_code == 204 or not response.content:
        return None
    return response.json()


def get(path: str, *, params: dict | None = None, auth: bool = True) -> Any:
    return _request("GET", path, params=params, auth=auth)


def post(path: str, *, json_body: Any = None, params: dict | None = None, auth: bool = True) -> Any:
    return _request("POST", path, json_body=json_body, params=params, auth=auth)


def post_file(path: str, *, field: str, filename: str, data: bytes, content_type: str | None = None,
              timeout: float = 120) -> Any:
    """Multipart upload of one file. A longer timeout than normal calls: scans and photos are OCR'd on the server."""
    return _request("POST", path, files={field: (filename, data, content_type or "application/octet-stream")}, timeout=timeout)
