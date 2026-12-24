"""Environment configuration tests for the MySQL engine factory."""

import pytest

from src.database import connection


@pytest.mark.parametrize("missing_name", ["DB_USER", "DB_PASSWORD", "DB_HOST", "DB_NAME"])
def test_connection_requires_explicit_database_environment(monkeypatch, missing_name):
    for name in ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_NAME"):
        monkeypatch.setenv(name, "configured-value")
    monkeypatch.delenv(missing_name)

    with pytest.raises(RuntimeError, match=missing_name):
        connection.get_db_connection()


def test_connection_uses_explicit_environment_values(monkeypatch):
    settings = {
        "DB_USER": "etl_user",
        "DB_PASSWORD": "do-not-print-this",
        "DB_HOST": "db.example.test",
        "DB_NAME": "novamart_etl_db",
        "DB_PORT": "3307",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    captured = {}
    sentinel_engine = object()

    def fake_create_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return sentinel_engine

    monkeypatch.setattr(connection, "create_engine", fake_create_engine)

    assert connection.get_db_connection() is sentinel_engine
    assert captured["url"].drivername == "mysql+pymysql"
    assert captured["url"].username == "etl_user"
    assert captured["url"].password == "do-not-print-this"
    assert captured["url"].host == "db.example.test"
    assert captured["url"].port == 3307
    assert captured["url"].database == "novamart_etl_db"
    assert captured["kwargs"] == {"pool_pre_ping": True, "pool_recycle": 3600}


def test_invalid_database_port_fails_before_engine_creation(monkeypatch):
    for name, value in {
        "DB_USER": "etl_user", "DB_PASSWORD": "password",
        "DB_HOST": "localhost", "DB_NAME": "novamart_etl_db",
        "DB_PORT": "invalid",
    }.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(RuntimeError, match="DB_PORT"):
        connection.get_db_connection()


def test_connection_failure_does_not_print_exception_text(capsys):
    class BrokenEngine:
        def connect(self):
            raise RuntimeError("password=must-not-appear")

    assert connection.test_connection(BrokenEngine()) is False
    output = capsys.readouterr().out
    assert "RuntimeError" in output
    assert "must-not-appear" not in output
