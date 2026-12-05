"""End-to-end integration tests for FastAPI endpoints, OpenAPI contract, and CLI demo."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from yieldforge.api.app import app

client = TestClient(app)


def _sample_ts_json() -> dict[str, object]:
    return {
        "face_value": "100.00",
        "coupon_rate": "0.08",
        "structure": "FIXED",
        "frequency": 2,
        "day_count": "ACT_ACT_ICMA",
        "business_day": "UNADJUSTED",
        "calendar": "WEEKENDS",
        "end_of_month": False,
        "issue_date": "2024-03-15",
        "maturity_date": "2028-03-15",
        "stub": "SHORT_FIRST",
        "redemption_pct": "100",
    }


def test_health_conventions_and_openapi_contract() -> None:
    """Health, UI index, conventions, and OpenAPI schema expose required paths."""
    r_ui = client.get("/")
    assert r_ui.status_code == 200
    assert "YieldForge" in r_ui.text
    assert r_ui.headers.get("content-security-policy") == "default-src 'self'"

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_conv = client.get("/v1/conventions")
    assert r_conv.status_code == 200
    assert "ACT_ACT_ICMA" in r_conv.json()["day_count"]

    r_openapi = client.get("/openapi.json")
    assert r_openapi.status_code == 200
    paths = r_openapi.json()["paths"]
    for expected_path in (
        "/health",
        "/v1/conventions",
        "/v1/schedule",
        "/v1/price",
        "/v1/yield",
        "/v1/price/curve",
        "/v1/spread",
        "/v1/batch",
        "/v1/batch/verify",
        "/v1/demand/elasticity",
    ):
        assert expected_path in paths


def test_price_yield_schedule_roundtrip_via_api() -> None:
    """API /v1/schedule, /v1/price, and /v1/yield round-trip cleanly."""
    ts = _sample_ts_json()
    r_sched = client.post("/v1/schedule", json={"term_sheet": ts})
    assert r_sched.status_code == 200
    assert len(r_sched.json()["periods"]) == 8

    r_price = client.post(
        "/v1/price",
        json={"term_sheet": ts, "settlement_date": "2025-05-10", "yield": "0.0750"},
    )
    assert r_price.status_code == 200
    clean = r_price.json()["clean_price"]

    r_yield = client.post(
        "/v1/yield",
        json={"term_sheet": ts, "settlement_date": "2025-05-10", "clean_price": clean},
    )
    assert r_yield.status_code == 200
    assert abs(float(r_yield.json()["yield"]) - 0.075) < 1e-8


def test_curve_spread_batch_and_demand_endpoints() -> None:
    """API /v1/price/curve, /v1/spread, /v1/batch, /v1/batch/verify, and /v1/demand/elasticity."""
    ts = _sample_ts_json()
    curve = {
        "as_of": "2025-01-15",
        "interpolation": "LINEAR_ZERO",
        "flat_extrapolation": True,
        "points": [
            {"tenor_years": "0.5", "zero_rate": "0.05"},
            {"tenor_years": "5.0", "zero_rate": "0.07"},
        ],
    }
    r_cp = client.post(
        "/v1/price/curve",
        json={
            "term_sheet": ts,
            "settlement_date": "2025-05-10",
            "curve": curve,
            "z_spread": "0.01",
        },
    )
    assert r_cp.status_code == 200
    clean = r_cp.json()["clean_price"]

    r_sp = client.post(
        "/v1/spread",
        json={
            "term_sheet": ts,
            "settlement_date": "2025-05-10",
            "curve": curve,
            "clean_price": clean,
        },
    )
    assert r_sp.status_code == 200
    assert abs(float(r_sp.json()["z_spread"]) - 0.01) < 1e-8

    r_batch = client.post(
        "/v1/batch",
        json={
            "items": [
                {"term_sheet": ts, "settlement_date": "2025-05-10", "yield": "0.07"},
                {"term_sheet": ts, "settlement_date": "2030-05-10", "yield": "0.07"},
            ],
            "engine": "fast",
            "workers": 1,
        },
    )
    assert r_batch.status_code == 200
    assert r_batch.json()["status"] == "completed_with_errors"
    assert r_batch.json()["n_errors"] == 1

    r_ver = client.post(
        "/v1/batch/verify",
        json={"items": [{"term_sheet": ts, "settlement_date": "2025-05-10", "yield": "0.07"}]},
    )
    assert r_ver.status_code == 200
    assert r_ver.json()["passed"] is True

    r_dem = client.post(
        "/v1/demand/elasticity",
        json={
            "term_sheet": ts,
            "settlement_date": "2025-05-10",
            "bids": [
                {"bid_yield": "0.05", "quantity": "1000"},
                {"bid_yield": "0.06", "quantity": "1500"},
                {"bid_yield": "0.07", "quantity": "2000"},
            ],
            "target_size": "3000",
            "n_bootstrap": 50,
        },
    )
    assert r_dem.status_code == 200
    assert r_dem.json()["cutoff"]["insufficient_demand"] is False


def test_extra_forbid_and_error_envelope() -> None:
    """Unknown fields rejected (422) and YieldForgeError returns structured error JSON."""
    ts = _sample_ts_json()
    bad_ts = {**ts, "unknown_field": 123}
    r_extra = client.post("/v1/schedule", json={"term_sheet": bad_ts})
    assert r_extra.status_code == 422
    assert r_extra.json()["error"]["code"] == "INVALID_TERM_SHEET"

    r_err = client.post(
        "/v1/price",
        json={"term_sheet": ts, "settlement_date": "2030-01-01", "yield": "0.05"},
    )
    assert r_err.status_code == 400
    assert r_err.json()["error"]["code"] == "SETTLEMENT_AFTER_MATURITY"


def test_calendar_resolution_and_unknown_rejected() -> None:
    """US_FEDERAL calendar resolves and unknown calendars fail closed with 400."""
    ts = _sample_ts_json()
    r_fed = client.post("/v1/schedule", json={"term_sheet": {**ts, "calendar": "US_FEDERAL"}})
    assert r_fed.status_code == 200

    r_bad = client.post("/v1/schedule", json={"term_sheet": {**ts, "calendar": "MARS_CAL"}})
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "UNSUPPORTED_CONVENTION"


def test_json_body_size_cap() -> None:
    """POST body exceeding 10 MB returns 413 PAYLOAD_TOO_LARGE."""
    oversized = b'{"pad":"' + (b"x" * (10 * 1024 * 1024 + 100)) + b'"}'
    r = client.post(
        "/v1/schedule",
        content=oversized,
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_csv_upload_and_sqlite_runs(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    """CSV batch endpoint (text/csv and multipart) and SQLite /v1/runs endpoints work."""
    monkeypatch.setenv("YF_DB_PATH", str(tmp_path / "api_runs.sqlite3"))

    csv_body = (
        "id,face_value,coupon_rate,structure,frequency,day_count,business_day,"
        "issue_date,maturity_date,settlement_date,yield\n"
        "B1,100,0.05,FIXED,2,ACT_ACT_ICMA,FOLLOWING,2025-01-15,2027-01-15,2025-05-10,0.048\n"
    )
    r_csv = client.post(
        "/v1/batch/csv?engine=fast&workers=1",
        content=csv_body.encode("utf-8"),
        headers={"Content-Type": "text/csv"},
    )
    assert r_csv.status_code == 200
    assert r_csv.json()["n_items"] == 1
    assert r_csv.json()["n_errors"] == 0

    r_mp = client.post(
        "/v1/batch/csv?engine=reference&workers=1",
        files={"file": ("bonds.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert r_mp.status_code == 200
    assert r_mp.json()["n_items"] == 1

    r_runs = client.get("/v1/runs?limit=5")
    assert r_runs.status_code == 200
    runs = r_runs.json()["runs"]
    assert len(runs) >= 2

    run_id = runs[0]["run_id"]
    r_one = client.get(f"/v1/runs/{run_id}")
    assert r_one.status_code == 200
    assert r_one.json()["run_id"] == run_id

    r_missing = client.get("/v1/runs/does_not_exist")
    assert r_missing.status_code == 404
    assert r_missing.json()["error"]["code"] == "NOT_FOUND"


def test_security_headers_api_key_and_rate_limit(monkeypatch: MonkeyPatch) -> None:
    """Verify security headers, constant-time API key auth, and 429 rate limiting."""
    from yieldforge.api.app import _RATE_LIMITER

    r_home = client.get("/")
    assert r_home.status_code == 200
    assert r_home.headers.get("x-content-type-options") == "nosniff"
    assert r_home.headers.get("x-frame-options") == "DENY"
    assert r_home.headers.get("referrer-policy") == "no-referrer"
    assert r_home.headers.get("content-security-policy") == "default-src 'self'"

    monkeypatch.setenv("YF_API_KEY", "test-secret-key")
    r_unauth = client.get("/v1/conventions")
    assert r_unauth.status_code == 401
    assert r_unauth.json()["error"]["code"] == "UNAUTHORIZED"

    r_auth = client.get("/v1/conventions", headers={"X-API-Key": "test-secret-key"})
    assert r_auth.status_code == 200
    assert r_auth.headers.get("cache-control") == "no-store"

    orig_limit = _RATE_LIMITER.limit_rpm
    _RATE_LIMITER.reset()
    _RATE_LIMITER.limit_rpm = 2
    try:
        assert (
            client.get("/v1/conventions", headers={"X-API-Key": "test-secret-key"}).status_code
            == 200
        )
        assert (
            client.get("/v1/conventions", headers={"X-API-Key": "test-secret-key"}).status_code
            == 200
        )
        r_429 = client.get("/v1/conventions", headers={"X-API-Key": "test-secret-key"})
        assert r_429.status_code == 429
        assert r_429.json()["error"]["code"] == "RATE_LIMITED"
        assert r_429.headers.get("retry-after") == "60"
    finally:
        _RATE_LIMITER.limit_rpm = orig_limit
        _RATE_LIMITER.reset()
