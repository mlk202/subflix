"""Small client for the SUBFLIX API used by the control panel."""

import os

import requests

TIMEOUT = 15


class ApiError(Exception):
    pass


def api_url() -> str:
    return os.getenv("SUBFLIX_API_URL", "http://127.0.0.1:8000").rstrip("/")


def _request(method: str, path: str, **kwargs) -> dict:
    try:
        response = requests.request(method, f"{api_url()}{path}", timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        raise ApiError(f"API is not reachable at {api_url()}.") from exc
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ApiError(f"{detail}")
    return response.json()


def health() -> dict:
    return _request("GET", "/health")


def model_info() -> dict:
    return _request("GET", "/model/info")


def predict(payload: dict) -> dict:
    return _request("POST", "/predict", json=payload)


def notify(payload: dict, name: str) -> dict:
    return _request("POST", "/notify", json={**payload, "name": name})
