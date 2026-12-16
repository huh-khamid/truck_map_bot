"""OpenRouteService client — geocoding + HGV routing with extra info warnings."""
from __future__ import annotations

import aiohttp

from truckbot import config

# ORS waytype values indicating ferry
_FERRY_WAYTYPE = 9
# ORS surface values considered unpaved
_UNPAVED_SURFACES = frozenset({2, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18})
# ORS tollway value
_TOLL_VALUE = 1

# Known ORS warning codes → Russian text
_ORS_WARN_TEXTS: dict[int, str] = {
    1: "На маршруте есть дороги с ограничениями доступа",
    3: "Маршрут содержит паромные переправы",
    4: "На маршруте есть грунтовые дороги",
}


def _geo_url() -> str:
    return f"{config.ORS_BASE_URL}/pelias/v1/search"


def _rev_url() -> str:
    return f"{config.ORS_BASE_URL}/pelias/v1/reverse"


def _dir_url() -> str:
    return f"{config.ORS_BASE_URL}/openrouteservice/v2/directions/driving-hgv/geojson"


async def geocode(
    session: aiohttp.ClientSession, text: str
) -> tuple[float, float, str] | None:
    """Return (lon, lat, label) or None."""
    params = {"api_key": config.ORS_API_KEY, "text": text, "size": 1}
    async with session.get(_geo_url(), params=params) as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
    features = data.get("features", [])
    if not features:
        return None
    coords = features[0]["geometry"]["coordinates"]
    label = features[0]["properties"].get("label", text)
    return float(coords[0]), float(coords[1]), label


async def reverse_geocode(
    session: aiohttp.ClientSession, lon: float, lat: float
) -> str:
    """Return human-readable address string."""
    params = {
        "api_key": config.ORS_API_KEY,
        "point.lon": lon,
        "point.lat": lat,
        "size": 1,
    }
    async with session.get(_rev_url(), params=params) as resp:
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


def _extra_warnings(extras: dict) -> list[str]:
    warn: list[str] = []
    seen: set[str] = set()

    def _add(msg: str) -> None:
        if msg not in seen:
            seen.add(msg)
            warn.append(msg)

    for s in extras.get("waytype", {}).get("summary", []):
        if s.get("value") == _FERRY_WAYTYPE and s.get("distance", 0) > 0:
            _add("Маршрут содержит паромные переправы")
            break

    for s in extras.get("surface", {}).get("summary", []):
        if s.get("value") in _UNPAVED_SURFACES and s.get("distance", 0) > 0:
            _add("На маршруте есть грунтовые / неасфальтированные участки")
            break

    for s in extras.get("tollways", {}).get("summary", []):
        if s.get("value") == _TOLL_VALUE and s.get("distance", 0) > 0:
            _add("На маршруте есть платные дороги")
            break

    return warn


def _parse_ors_warnings(raw: list[dict]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for w in raw:
        code = w.get("code")
        text: str = _ORS_WARN_TEXTS.get(code) or w.get("message", "")  # type: ignore[assignment]
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


async def get_route(
    session: aiohttp.ClientSession,
    from_lonlat: tuple[float, float],
    to_lonlat: tuple[float, float],
    height: float,
    weight: float,
    length: float,
    width: float,
) -> RouteResult | str:
    """Return RouteResult on success or an error string."""
    body = {
        "coordinates": [list(from_lonlat), list(to_lonlat)],
        "extra_info": ["waytype", "surface", "tollways"],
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
        "Accept": "application/geo+json, application/json",
    }
    async with session.post(_dir_url(), json=body, headers=headers) as resp:
        # ORS returns application/geo+json on success; content_type=None skips
        # the aiohttp content-type check that would otherwise raise ContentTypeError
        data = await resp.json(content_type=None)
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

    warnings: list[str] = []
    warnings += _parse_ors_warnings(props.get("warnings", []))
    warnings += _extra_warnings(props.get("extras", {}))

    # Deduplicate while preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for w in warnings:
        if w not in seen:
            seen.add(w)
            deduped.append(w)

    return RouteResult(distance_km, duration_sec, coords, deduped)
