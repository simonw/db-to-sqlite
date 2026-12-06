import pytest
from click.testing import CliRunner

from db_to_sqlite.cli import cli


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "postgresql://user:p%40ss@localhost:5433/db?sslmode=require",
            "postgresql+psycopg2://user:p%40ss@localhost:5433/db?sslmode=require",
        ),
        ("postgres://localhost/db", "postgresql+psycopg2://localhost/db"),
        ("postgresql+psycopg2://localhost/db", "postgresql+psycopg2://localhost/db"),
        ("postgresql+psycopg://localhost/db", "postgresql+psycopg://localhost/db"),
        ("mysql://localhost/db", "mysql://localhost/db"),
        ("sqlite:///input.db", "sqlite:///input.db"),
    ],
)
def test_cli_selects_postgresql_driver(monkeypatch, tmp_path, url, expected):
    class ConnectionAttempt(Exception):
        pass

    def create_engine(connection, *, connect_args):
        assert connection == expected
        assert connect_args == {}
        raise ConnectionAttempt

    monkeypatch.setattr("db_to_sqlite.cli.create_engine", create_engine)
    result = CliRunner().invoke(cli, [url, str(tmp_path / "out.db"), "--all"])
    assert isinstance(result.exception, ConnectionAttempt), result.exception
