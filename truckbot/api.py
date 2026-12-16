"""REST API endpoints for the Telegram Mini App."""
from __future__ import annotations

import hashlib
import hmac
import json
import urllib.parse

from aiohttp import web

from truckbot import config, database
from truckbot.services import gpx as gpx_svc
from truckbot.services import ors


# ── Auth ──────────────────────────────────────────────────────────────────────

def _verify_init_data(raw: str) -> int | None:
    """Validate Telegram WebApp initData; return user_id or None."""
    try:
        params = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
        received = params.pop("hash", None)
        if not received:
            return None
        data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
        secret = hmac.new(
            key=b"WebAppData",
            msg=config.BOT_TOKEN.encode(),
            digestmod=hashlib.sha256,
        ).digest()
        expected = hmac.new(
            key=secret,
            msg=data_check.encode(),
            digestmod=hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, received):
            return None
        user = json.loads(params.get("user", "{}"))
        return int(user["id"])
    except Exception:
        return None


def _auth(request: web.Request) -> int | None:
    return _verify_init_data(request.headers.get("X-Telegram-Init-Data", ""))


def _j(data: object, status: int = 200) -> web.Response:
    resp = web.json_response(data, status=status)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


def _allowed(user_id: int | None) -> bool:
    return user_id is not None and user_id in config.ALLOWED_IDS


# ── Handlers ──────────────────────────────────────────────────────────────────

async def get_me(request: web.Request) -> web.Response:
    uid = _auth(request)
    if not _allowed(uid):
        return _j({"error": "Unauthorized"}, 401)
    user = await database.get_user(request.app["db_pool"], uid)
    if not user:
        return _j({})
    return _j({
        "first_name":      user.get("first_name", ""),
        "tractor_length":  user.get("tractor_length"),
        "weight_empty":    user.get("weight_empty"),
        "vehicle_height":  user.get("vehicle_height"),
        "vehicle_width":   user.get("vehicle_width") or 2.55,
        "last_cargo_weight": user.get("last_cargo_weight"),
        "last_cargo_height": user.get("last_cargo_height"),
    })


async def put_me(request: web.Request) -> web.Response:
    uid = _auth(request)
    if not _allowed(uid):
        return _j({"error": "Unauthorized"}, 401)
    try:
        body = await request.json()
        length = float(body["tractor_length"])
        weight = float(body["weight_empty"])
        height = float(body["vehicle_height"])
        width  = float(body.get("vehicle_width", 2.55))
    except (KeyError, ValueError, TypeError):
        return _j({"error": "Bad request"}, 400)
    pool = request.app["db_pool"]
    existing = await database.get_user(pool, uid)
    tg_user = json.loads(
        dict(urllib.parse.parse_qsl(
            request.headers.get("X-Telegram-Init-Data", ""),
            keep_blank_values=True,
        )).get("user", "{}")
    )
    if existing:
        await database.update_user(
            pool, uid,
            tractor_length=length,
            weight_empty=weight,
            vehicle_height=height,
            vehicle_width=width,
        )
    else:
        await database.upsert_user(
            pool, uid,
            username=tg_user.get("username", ""),
            first_name=tg_user.get("first_name", ""),
            tractor_length=length,
            weight_empty=weight,
            vehicle_height=height,
            vehicle_width=width,
        )
    return _j({"ok": True})


async def post_route(request: web.Request) -> web.Response:
    uid = _auth(request)
    if not _allowed(uid):
        return _j({"error": "Unauthorized"}, 401)
    try:
        body = await request.json()
        from_lon      = float(body["from_lon"])
        from_lat      = float(body["from_lat"])
        to_lon        = float(body["to_lon"])
        to_lat        = float(body["to_lat"])
        cargo_weight  = float(body["cargo_weight"])
        cargo_height  = float(body["cargo_height"])
    except (KeyError, ValueError, TypeError):
        return _j({"error": "Bad request"}, 400)
    pool    = request.app["db_pool"]
    session = request.app["http_session"]
    user = await database.get_user(pool, uid)
    if not user or not user.get("tractor_length"):
        return _j({"error": "Параметры ТС не заданы"}, 400)
    total_weight = round(user["weight_empty"] + cargo_weight, 2)
    eff_height   = max(user["vehicle_height"], cargo_height)
    await database.update_user(
        pool, uid,
        last_cargo_weight=cargo_weight,
        last_cargo_height=cargo_height,
    )
    result = await ors.get_route(
        session=session,
        from_lonlat=(from_lon, from_lat),
        to_lonlat=(to_lon, to_lat),
        height=eff_height,
        weight=total_weight,
        length=user["tractor_length"],
        width=user["vehicle_width"] or 2.55,
    )
    if isinstance(result, str):
        return _j({"error": result})
    import asyncio
    from_name, to_name = await asyncio.gather(
        ors.reverse_geocode(session, from_lon, from_lat),
        ors.reverse_geocode(session, to_lon, to_lat),
    )
    gpx_content = gpx_svc.build_gpx(
        result.coordinates, name=f"{from_name} → {to_name}"
    )
    return _j({
        "ok":           True,
        "distance_km":  result.distance_km,
        "duration_str": result.duration_str,
        "warnings":     result.warnings,
        "from_name":    from_name,
        "to_name":      to_name,
        "total_weight": total_weight,
        "eff_height":   eff_height,
        "gpx":          gpx_content,
    })


async def _options(request: web.Request) -> web.Response:
    resp = web.Response(status=204)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Telegram-Init-Data"
    return resp


def setup_routes(app: web.Application) -> None:
    app.router.add_get("/api/me", get_me)
    app.router.add_put("/api/me", put_me)
    app.router.add_post("/api/route", post_route)
    app.router.add_route("OPTIONS", "/api/me",    _options)
    app.router.add_route("OPTIONS", "/api/route", _options)
