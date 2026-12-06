import sqlite3
from contextlib import closing

import pytest
from click.testing import CliRunner
from sqlalchemy.exc import NoSuchTableError, OperationalError

from db_to_sqlite.cli import cli


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "source.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(
            """
            CREATE TABLE present (id INTEGER PRIMARY KEY, name TEXT);
            INSERT INTO present VALUES (1, 'example');
            CREATE VIEW present_view AS SELECT id, name FROM present;
            """
        )
    return "sqlite:///{}".format(path.as_posix())


@pytest.mark.parametrize("table", ["present", "present_view"])
def test_skip_missing_requested_table(source, tmp_path, table):
    target = tmp_path / "output.db"
    result = CliRunner().invoke(
        cli,
        [
            source,
            str(target),
            "--table",
            "absent",
            "--table",
            table,
            "--skip-missing-tables",
        ],
    )
    assert result.exit_code == 0, result.output
    assert result.stderr == "Skipping missing source table 'absent'\n"
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT id, name FROM " + table).fetchall() == [
            (1, "example")
        ]
        assert (
            db.execute(
                "SELECT name FROM sqlite_master WHERE name = 'absent'"
            ).fetchone()
            is None
        )


def test_missing_requested_table_is_an_error_by_default(source, tmp_path):
    result = CliRunner().invoke(
        cli,
        [
            source,
            str(tmp_path / "output.db"),
            "--table",
            "present",
            "--table",
            "absent",
        ],
    )
    assert result.exit_code != 0
    assert isinstance(result.exception, NoSuchTableError)
    assert "Skipping missing source table" not in result.output


def test_skip_missing_tables_cannot_be_combined_with_all(source, tmp_path):
    result = CliRunner().invoke(
        cli, [source, str(tmp_path / "output.db"), "--all", "--skip-missing-tables"]
    )
    assert result.exit_code != 0
    assert "--skip-missing-tables requires --table without --all" in result.output


@pytest.mark.parametrize("existing", [False, True])
def test_all_missing_leaves_destination_untouched(source, tmp_path, existing):
    target = tmp_path / "output.db"
    if existing:
        with closing(sqlite3.connect(target)) as db:
            db.executescript(
                "CREATE TABLE keep_me (id INTEGER); INSERT INTO keep_me VALUES (1);"
            )
        original = target.read_bytes()
    result = CliRunner().invoke(
        cli,
        [source, str(target), "--table", "absent", "--skip-missing-tables"],
    )
    assert result.exit_code == 0, result.output
    assert result.stderr == "Skipping missing source table 'absent'\n"
    if existing:
        assert target.read_bytes() == original
    else:
        assert not target.exists()


def test_all_skipped_still_runs_requested_sql(source, tmp_path):
    target = tmp_path / "output.db"
    result = CliRunner().invoke(
        cli,
        [
            source,
            str(target),
            "--table",
            "absent",
            "--skip-missing-tables",
            "--sql",
            "SELECT id, name FROM present",
            "--output",
            "from_query",
        ],
    )
    assert result.exit_code == 0, result.output
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT id, name FROM from_query").fetchall() == [
            (1, "example")
        ]


def test_all_skip_control_is_unchanged(source, tmp_path):
    target = tmp_path / "output.db"
    result = CliRunner().invoke(
        cli, [source, str(target), "--all", "--skip", "present"]
    )
    assert result.exit_code == 0, result.output
    assert "Skipping missing source table" not in result.output
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_skip_missing_does_not_suppress_query_errors(source, tmp_path):
    target = tmp_path / "output.db"
    result = CliRunner().invoke(
        cli,
        [
            source,
            str(target),
            "--table",
            "absent",
            "--skip-missing-tables",
            "--sql",
            "SELECT * FROM absent",
            "--output",
            "from_query",
        ],
    )
    assert isinstance(result.exception, OperationalError)
