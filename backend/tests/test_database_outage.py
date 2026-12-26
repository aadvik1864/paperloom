from unittest.mock import MagicMock, Mock
import pytest
from sqlalchemy.exc import OperationalError
from app import create_app
from conftest import TestConfig
from extensions import db


@pytest.fixture
def outage_app(tmp_path, monkeypatch):
    bundle = tmp_path / "frontend_dist"
    bundle.mkdir()
    (bundle / "index.html").write_text('<html><div id="root">Paperloom</div></html>', encoding="utf-8")
    (bundle / "assets").mkdir()
    (bundle / "assets" / "app.js").write_text('console.log("Paperloom");', encoding="utf-8")
    clock = [100.0]
    monkeypatch.setattr("services.database_readiness.monotonic", lambda: clock[0])
    probe = Mock(side_effect=OperationalError("connect", {}, Exception("private-database-credential")))
    monkeypatch.setattr("services.database_readiness.inspect", probe)
    monkeypatch.setattr("app.Redis.from_url", Mock(return_value=MagicMock()))
    create_tables = Mock()
    monkeypatch.setattr(db, "create_all", create_tables)
    config = type("OutageConfig", (TestConfig,), {
        "TESTING": False,
        "ENVIRONMENT": "production",
        "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg2://user:unused@127.0.0.1:1/paperloom_test",
        "RATELIMIT_STORAGE_URI": "redis://127.0.0.1:6379",
        "CORS_ORIGINS": ["https://paperloom.example"],
        "FRONTEND_DIST": bundle,
    })
    app = create_app(config)
    yield app, probe, clock
    create_tables.assert_not_called()
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def ready_schema():
    schema = Mock()
    schema.has_table.return_value = True
    schema.get_columns.side_effect = lambda name: [{"name": column.name} for column in db.metadata.tables[name].columns]
    return schema


def test_production_outage_keeps_frontend_and_liveness_available(outage_app, caplog):
    app, probe, clock = outage_app
    client = app.test_client()
    for path in ("/", "/about", "/browse", "/login"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.mimetype == "text/html"
        assert "object-src 'none'" in response.headers["Content-Security-Policy"]
        assert response.headers["Cache-Control"] == "no-store"
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/live").json == {"status": "alive", "service": "paperloom"}
    assert client.get("/version").status_code == 200
    assert client.get("/.env").status_code == 404
    assert client.get("/api/missing").status_code == 404
    assert probe.call_count == 1
    assert "private-database-credential" not in caplog.text
    assert app.config["SQLALCHEMY_ENGINE_OPTIONS"]["connect_args"]["connect_timeout"] == 3


def test_production_outage_blocks_data_requests_without_reconnecting(outage_app):
    app, probe, clock = outage_app
    client = app.test_client()
    for path in ("/api/papers", "/api/blogs", "/api/auth/me", "/api/admin/users"):
        response = client.get(path)
        assert response.status_code == 503
        assert response.json["code"] == "service_unavailable"
        assert response.headers["Retry-After"] == "15"
        assert response.headers["Cache-Control"] == "no-store"
        assert "private-database-credential" not in response.text
    assert client.post("/api/auth/login", json={"profile_name": "unused", "password": "Unused-test-password"}).status_code == 503
    health = client.get("/health")
    assert health.status_code == 503
    assert health.json == {"status": "unavailable", "service": "paperloom"}
    assert probe.call_count == 1
    assert client.post("/api/auth/login", json={}, headers={
        "Origin": "https://untrusted.example", "X-Paperloom-Session": "cookie",
    }).status_code == 403


def test_data_services_recover_after_retry_interval_without_restart(outage_app, monkeypatch):
    app, probe, clock = outage_app
    client = app.test_client()
    probe.side_effect = None
    probe.return_value = ready_schema()
    assert client.get("/api/papers/capabilities").status_code == 503
    clock[0] += 15
    assert client.get("/api/papers/capabilities").status_code == 200
    assert client.get("/api/admin/users").status_code == 401
    monkeypatch.setattr(db.session, "execute", Mock())
    assert client.get("/health").json == {"status": "healthy", "service": "paperloom"}
    assert probe.call_count == 2


def test_incomplete_schema_does_not_enable_data_services(outage_app):
    app, probe, clock = outage_app
    probe.side_effect = None
    probe.return_value = Mock(has_table=Mock(return_value=False))
    clock[0] += 15
    client = app.test_client()
    assert client.get("/api/papers").status_code == 503
    assert client.get("/health").status_code == 503
    assert client.get("/").status_code == 200
    assert probe.call_count == 2


def test_runtime_connection_failure_returns_to_cached_unavailable_state(outage_app):
    app, probe, clock = outage_app
    probe.side_effect = None
    probe.return_value = ready_schema()
    clock[0] += 15

    @app.get("/api/test-connection-loss")
    def connection_loss():
        raise OperationalError("query", {}, Exception("private-database-credential"))

    client = app.test_client()
    assert client.get("/api/test-connection-loss").status_code == 503
    assert client.get("/api/papers").status_code == 503
    assert client.get("/").status_code == 200
    assert probe.call_count == 2
