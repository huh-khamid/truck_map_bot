"""OpenRouteService API client (geocoding + routing for HGV)."""
from __future__ import annotations

import aiohttp

import config

_GEO_URL = "https://api.openrouteservice.org/geocode/search"
_REV_URL = "https://api.openrouteservice.org/geocode/reverse"
_DIR_URL = "https://api.openrouteservice.org/v2/directions/driving-hgv/geojson"


async def geocode(session: aiohttp.ClientSession, text: str) -> tuple[float, float, str] | None:
    """Return (lon, lat, label) or None if nothing found."""
    params = {"api_key": config.ORS_API_KEY, "text": text, "size": 1}
    async with session.get(_GEO_URL, params=params) as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
    features = data.get("features", [])
    if not features:
        return None
    coords = features[0]["geometry"]["coordinates"]  # [lon, lat]
    label = features[0]["properties"].get("label", text)
    return float(coords[0]), float(coords[1]), label


async def reverse_geocode(session: aiohttp.ClientSession, lon: float, lat: float) -> str:
    """Return human-readable address string."""
    params = {
        "api_key": config.ORS_API_KEY,
        "point.lon": lon,
        "point.lat": lat,
        "size": 1,
    }
    async with session.get(_REV_URL, params=params) as resp:
        if resp.status != 200:
            return f"{lat:.5f}, {lon:.5f}"
        data = await resp.json()
    features = data.get("features", [])
    if not features:
        return f"{lat:.5f}, {lon:.5f}"
    return features[0]["properties"].get("label", f"{lat:.5f}, {lon:.5f}")


class RouteResult:
    def __init__(
        self,
        distance_km: float,
        duration_sec: float,
        coordinates: list[list[float]],
        warnings: list[str],
    ):
        self.distance_km = distance_km
        self.duration_sec = duration_sec
        self.coordinates = coordinates
        self.warnings = warnings

    @property
    def duration_str(self) -> str:
        total = int(self.duration_sec)
        hours, minutes = divmod(total // 60, 60)
        if hours:
            return f"{hours} ч {minutes} мин"
        return f"{minutes} мин"


async def get_route(
    session: aiohttp.ClientSession,
    from_lonlat: tuple[float, float],
    to_lonlat: tuple[float, float],
    height: float,
    weight: float,
    length: float,
    width: float,
) -> RouteResult | str:
    """
    Return RouteResult on success, or an error string on failure.
    weight/height/length/width are in SI units (tons / metres).
    """
    body = {
        "coordinates": [list(from_lonlat), list(to_lonlat)],
        "options": {
            "vehicle_type": "hgv",
            "profile_params": {
                "restrictions": {
                    "height": round(height, 2),
                    "weight": round(weight, 2),
                    "length": round(length, 2),
                    "width": round(width, 2),
                }
            },
        },
        "units": "km",
    }
    headers = {
        "Authorization": config.ORS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with session.post(_DIR_URL, json=body, headers=headers) as resp:
        data = await resp.json()
        if resp.status != 200:
            err = data.get("error", {})
            return err.get("message", f"ORS error {resp.status}")

    features = data.get("features", [])
    if not features:
        return "Маршрут не найден"

    props = features[0]["properties"]
    summary = props.get("summary", {})
    distance_km = float(summary.get("distance", 0))
    duration_sec = float(summary.get("duration", 0))
    coords = features[0]["geometry"]["coordinates"]

    raw_warnings = props.get("warnings", [])
    warnings: list[str] = [w.get("message", str(w)) for w in raw_warnings if w]

    return RouteResult(distance_km, duration_sec, coords, warnings)
