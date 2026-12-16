"""Unit tests for config validation (_collect_errors)."""
import pytest
from truckbot.config import _collect_errors


def _env(**overrides):
    base = {
        "BOT_TOKEN": "1234567890:AAAAAAAAAAAAAAAAAAAAABBBBBBBBBBBbbbb",
        "DATABASE_URL": "postgresql://localhost/db",
        "ORS_API_KEY": "key",
        "ALLOWED_IDS": "111",
    }
    base.update(overrides)
    return base


def test_valid_config():
    cfg, errs = _collect_errors(_env())
    assert errs == []
    assert cfg["BOT_TOKEN"] == "1234567890:AAAAAAAAAAAAAAAAAAAAABBBBBBBBBBBbbbb"
    assert cfg["ALLOWED_IDS"] == {111}


def test_missing_bot_token():
    _, errs = _collect_errors(_env(BOT_TOKEN=""))
    assert any("BOT_TOKEN" in e for e in errs)


def test_missing_database_url():
    _, errs = _collect_errors(_env(DATABASE_URL=""))
    assert any("DATABASE_URL" in e for e in errs)


def test_missing_ors_api_key():
    _, errs = _collect_errors(_env(ORS_API_KEY=""))
    assert any("ORS_API_KEY" in e for e in errs)


def test_missing_allowed_ids():
    _, errs = _collect_errors(_env(ALLOWED_IDS=""))
    assert any("ALLOWED_IDS" in e for e in errs)


def test_too_many_allowed_ids():
    _, errs = _collect_errors(_env(ALLOWED_IDS="1,2,3,4,5,6"))
    assert any("5" in e for e in errs)


def test_duplicate_ids_counted_once():
    cfg, errs = _collect_errors(_env(ALLOWED_IDS="1,2,2,3"))
    assert errs == []
    assert cfg["ALLOWED_IDS"] == {1, 2, 3}


def test_exactly_five_ids():
    cfg, errs = _collect_errors(_env(ALLOWED_IDS="1,2,3,4,5"))
    assert errs == []
    assert len(cfg["ALLOWED_IDS"]) == 5


def test_postgres_scheme_normalized():
    cfg, errs = _collect_errors(_env(DATABASE_URL="postgres://user:pass@host/db"))
    assert errs == []
    assert cfg["DATABASE_URL"].startswith("postgresql://")


def test_sslmode_stripped():
    cfg, _ = _collect_errors(_env(DATABASE_URL="postgresql://host/db?sslmode=require"))
    assert "sslmode" not in cfg["DATABASE_URL"]


def test_channel_binding_stripped():
    cfg, _ = _collect_errors(
        _env(DATABASE_URL="postgresql://host/db?sslmode=require&channel_binding=require")
    )
    assert "channel_binding" not in cfg["DATABASE_URL"]
    assert "sslmode" not in cfg["DATABASE_URL"]


def test_neon_url_enables_ssl():
    cfg, _ = _collect_errors(
        _env(DATABASE_URL="postgresql://user:pass@ep-xxx.neon.tech/db?sslmode=require")
    )
    assert cfg["DATABASE_SSL"] is not None


def test_webhook_secret_valid():
    cfg, errs = _collect_errors(_env(WEBHOOK_SECRET="A" * 16))
    assert errs == []
    assert cfg["WEBHOOK_SECRET"] == "A" * 16


def test_webhook_secret_too_short():
    _, errs = _collect_errors(_env(WEBHOOK_SECRET="short"))
    assert any("WEBHOOK_SECRET" in e for e in errs)


def test_webhook_secret_invalid_chars():
    _, errs = _collect_errors(_env(WEBHOOK_SECRET="a" * 15 + "!"))
    assert any("WEBHOOK_SECRET" in e for e in errs)


def test_multiple_errors_collected():
    _, errs = _collect_errors(_env(BOT_TOKEN="", ORS_API_KEY="", ALLOWED_IDS=""))
    assert len(errs) >= 3


def test_ors_base_url_default():
    cfg, _ = _collect_errors(_env())
    assert cfg["ORS_BASE_URL"] == "https://api.openrouteservice.org"


def test_ors_base_url_custom():
    cfg, _ = _collect_errors(_env(ORS_BASE_URL="http://localhost:8080"))
    assert cfg["ORS_BASE_URL"] == "http://localhost:8080"
