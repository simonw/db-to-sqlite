import sqlite3
from contextlib import closing

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, event

from db_to_sqlite import cli


@pytest.mark.parametrize(
    "output_option, expected_exit_code",
    [(["--output", "result"], 0), ([], 1)],
    ids=["success", "usage-error"],
)
def test_source_connection_is_closed(tmp_path, monkeypatch, output_option, expected_exit_code):
    source = tmp_path / "source.sqlite"
    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE data (amount INTEGER)")
        conn.execute("INSERT INTO data VALUES (42)")
        conn.commit()

    dest = tmp_path / "dest.sqlite"
    engines = []
    events = []

    def make_engine(*args, **kwargs):
        engine = create_engine(*args, **kwargs)
        engines.append(engine)
        for name in ("checkout", "checkin", "close"):
            event.listen(engine, name, lambda *_args, name=name: events.append(name))
        return engine

    monkeypatch.setattr(cli, "create_engine", make_engine)
    try:
        result = CliRunner().invoke(
            cli.cli,
            [
                "sqlite:///{}".format(source.as_posix()),
                str(dest),
                "--sql",
                "SELECT amount FROM data",
                *output_option,
            ],
        )
        assert result.exit_code == expected_exit_code, result.output
        if expected_exit_code == 0:
            with closing(sqlite3.connect(dest)) as conn:
                assert conn.execute("SELECT amount FROM result").fetchall() == [(42,)]
        else:
            assert "--sql must be accompanied by --output" in result.output
        assert events == ["checkout", "checkin", "close"]
    finally:
        for engine in engines:
            engine.dispose()
