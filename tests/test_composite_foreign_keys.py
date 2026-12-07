import sqlite3

import pytest

from sqlite_utils.db import ForeignKey


@pytest.mark.parametrize("redact", [False, True])
def test_composite_foreign_keys(tmp_path, cli_runner, redact):
    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    with sqlite3.connect(source) as conn:
        conn.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE account (
                region TEXT, number INTEGER,
                PRIMARY KEY (region, number)
            );
            CREATE TABLE kind (id INTEGER PRIMARY KEY);
            CREATE TABLE entry (
                id INTEGER PRIMARY KEY,
                account_region TEXT, account_number INTEGER, kind_id INTEGER,
                FOREIGN KEY (account_region, account_number)
                    REFERENCES account (region, number),
                FOREIGN KEY (kind_id) REFERENCES kind (id)
            );
            INSERT INTO account VALUES ('west', 1), ('west', 2);
            INSERT INTO kind VALUES (1);
            INSERT INTO entry VALUES (1, 'west', 2, 1);
            """)

    args = [
        "sqlite:///{}".format(source.as_posix()),
        str(target),
        "--all",
        "--progress",
    ]
    if redact:
        args += ["--redact", "entry", "account_number"]
    result = cli_runner(args)
    assert result.exit_code == 0, result.output
    with sqlite3.connect(target) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        foreign_keys = conn.execute("PRAGMA foreign_key_list(entry)").fetchall()
        account_fk = [row for row in foreign_keys if row[2] == "account"]
        simple_fk = [row[3:5] for row in foreign_keys if row[2] == "kind"]
        assert simple_fk == [("kind_id", "id")]
        if redact:
            assert account_fk == []
            assert (
                conn.execute("SELECT account_number FROM entry").fetchone()[0] == "***"
            )
        elif hasattr(ForeignKey, "is_compound"):
            assert [row[1:5] for row in account_fk] == [
                (0, "account", "account_region", "region"),
                (1, "account", "account_number", "number"),
            ]
            assert account_fk[0][0] == account_fk[1][0]
            assert (
                "entry.account_region, account_number => account.region, number"
                in result.output
            )
        else:
            assert account_fk == []
            assert "skipping composite foreign key" in result.output
