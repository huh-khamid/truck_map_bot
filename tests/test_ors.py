"""Unit tests for ORS client using unittest.mock (aioresponses ≥ 0.8 required
for aiohttp 3.11; this avoids that version dependency entirely)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import ClientSession

from truckbot.services import ors


# ── Helpers ───────────────────────────────────────────────────────────────────

class _FakeResp:
    def __init__(self, status: int, payload: dict):
        self.status = status
        self._payload = payload

    async def json(self, **kwargs):
        return self._payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass


def _mock_get(payload, status=200):
    resp = _FakeResp(status, payload)
    return MagicMock(return_value=resp)


def _mock_post(payload, status=200):
    resp = _FakeResp(status, payload)
    return MagicMock(return_value=resp)


# ── Fixtures data ─────────────────────────────────────────────────────────────

GEO_RESPONSE = {
    "features": [{
        "geometry": {"coordinates": [37.617, 55.755]},
        "properties": {"label": "Москва, Россия"},
    }]
}

ROUTE_RESPONSE = {
    "features": [{
        "geometry": {"type": "LineString", "coordinates": [[37.617, 55.755], [38.0, 56.0]]},
        "properties": {
            "summary": {"distance": 123.4, "duration": 7200},
            "warnings": [],
            "extras": {
                "waytype": {"summary": []},
                "surface": {"summary": []},
                "tollways": {"summary": []},
            },
        },
    }]
}

ROUTE_WITH_WARNINGS = {
    "features": [{
        "geometry": {"type": "LineString", "coordinates": [[37.617, 55.755], [38.0, 56.0]]},
        "properties": {
            "summary": {"distance": 200.0, "duration": 10800},
            "warnings": [{"code": 1, "message": "Route has restricted segments"}],
            "extras": {
                "waytype": {"summary": [{"value": 9, "distance": 10.5, "amount": 5.25}]},
                "surface": {"summary": [{"value": 2, "distance": 5.0, "amount": 2.5}]},
                "tollways": {"summary": [{"value": 1, "distance": 20.0, "amount": 10.0}]},
            },
        },
    }]
}


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_geocode_success():
    async with ClientSession() as session:
        session.get = _mock_get(GEO_RESPONSE)
        result = await ors.geocode(session, "Москва")
    assert result is not None
    lon, lat, label = result
    assert lon == 37.617
    assert lat == 55.755
    assert "Москва" in label


@pytest.mark.asyncio
async def test_geocode_no_features():
    async with ClientSession() as session:
        session.get = _mock_get({"features": []})
        result = await ors.geocode(session, "невалидный адрес xyz")
    assert result is None


@pytest.mark.asyncio
async def test_geocode_server_error():
    async with ClientSession() as session:
        session.get = _mock_get({}, status=500)
        result = await ors.geocode(session, "test")
    assert result is None


@pytest.mark.asyncio
async def test_reverse_geocode_success():
    async with ClientSession() as session:
        session.get = _mock_get(GEO_RESPONSE)
        label = await ors.reverse_geocode(session, 37.617, 55.755)
    assert "Москва" in label


@pytest.mark.asyncio
async def test_reverse_geocode_fallback():
    async with ClientSession() as session:
        session.get = _mock_get({}, status=503)
        label = await ors.reverse_geocode(session, 37.617, 55.755)
    assert "55.755" in label
    assert "37.617" in label


@pytest.mark.asyncio
async def test_get_route_success():
    async with ClientSession() as session:
        session.post = _mock_post(ROUTE_RESPONSE)
        result = await ors.get_route(
            session,
            from_lonlat=(37.617, 55.755),
            to_lonlat=(38.0, 56.0),
            height=4.0, weight=20.0, length=18.0, width=2.55,
        )
    assert isinstance(result, ors.RouteResult)
    assert result.distance_km == pytest.approx(123.4)
    assert result.duration_sec == 7200
    assert result.warnings == []


@pytest.mark.asyncio
async def test_get_route_all_warnings():
    async with ClientSession() as session:
        session.post = _mock_post(ROUTE_WITH_WARNINGS)
        result = await ors.get_route(
            session,
            from_lonlat=(37.617, 55.755),
            to_lonlat=(38.0, 56.0),
            height=4.0, weight=20.0, length=18.0, width=2.55,
        )
    assert isinstance(result, ors.RouteResult)
    texts = " ".join(result.warnings)
    assert "ограничени" in texts       # restricted roads
    assert "паром" in texts            # ferry
    assert "грунтов" in texts          # unpaved
    assert "платн" in texts            # toll


@pytest.mark.asyncio
async def test_get_route_ors_error():
    async with ClientSession() as session:
        session.post = _mock_post({"error": {"message": "No route found"}}, status=400)
        result = await ors.get_route(
            session,
            from_lonlat=(0.0, 0.0),
            to_lonlat=(0.0, 0.0),
            height=4.0, weight=20.0, length=18.0, width=2.55,
        )
    assert isinstance(result, str)
    assert "No route found" in result


def test_duration_str_hours():
    r = ors.RouteResult(100, 7200, [], [])
    assert r.duration_str == "2 ч 0 мин"


def test_duration_str_minutes_only():
    r = ors.RouteResult(10, 1800, [], [])
    assert r.duration_str == "30 мин"
