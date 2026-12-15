"""DuckDB cache: sandboxed read-only queries, and tables loaded from raw files (docs/adr/0004)."""

import importlib.util
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from keel.errors import KeelError
from keel.kb import Doc, Kb

if TYPE_CHECKING:
    import duckdb

TABLE_SUFFIXES = frozenset({".xlsx", ".csv"})
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_COLUMNS = (
    "select column_name, data_type from information_schema.columns"
    " where table_name = ? order by ordinal_position"
)

Columns = list[tuple[str, str]]
Rows = list[tuple[Any, ...]]


def has_duckdb() -> bool:
    return importlib.util.find_spec("duckdb") is not None


def _require_duckdb() -> None:
    if not has_duckdb():
        msg = "duckdb not installed. Run: uv tool install --force keel-kb"
        raise KeelError(msg)


@contextmanager
def _as_keel_errors() -> Iterator[None]:
    """Show a DuckDB failure as one line of user error, not a traceback."""
    _require_duckdb()
    import duckdb

    try:
        yield
    except duckdb.Error as e:
        raise KeelError(str(e).splitlines()[0]) from e


def _identifier(name: str) -> str:
    """Return the table name quoted, so names like order or group work too."""
    if not _IDENTIFIER.match(name):
        msg = (
            f"table name '{name}' must start with a letter or underscore,"
            " then letters, digits, and underscores"
        )
        raise KeelError(msg)
    return f'"{name}"'


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def connect(kb: Kb, *, read_only: bool = True) -> "duckdb.DuckDBPyConnection":
    """Open the cache; read-only connections see only the loaded tables, no files, URLs, or SET."""
    _require_duckdb()
    import duckdb

    if read_only and not kb.db_path.exists():
        msg = (
            "no data yet. Run `keel index` after setup, or ingest a table: "
            "keel ingest <file.xlsx> --domain <d>"
        )
        raise KeelError(msg)
    kb.data.mkdir(exist_ok=True)
    if not read_only:
        return duckdb.connect(str(kb.db_path))
    config: dict[str, str | bool | int | float | list[str]] = {
        "enable_external_access": False,
        "lock_configuration": True,
    }
    return duckdb.connect(str(kb.db_path), read_only=True, config=config)


def run_select(kb: Kb, query: str, limit: int) -> tuple[list[str], Rows]:
    """Run one SELECT on the loaded tables; anything else is refused before it reaches DuckDB."""
    _require_duckdb()
    import duckdb

    query = query.strip().rstrip(";")
    with _as_keel_errors():
        statements = duckdb.extract_statements(query)
        if len(statements) != 1:
            msg = "one statement only"
            raise KeelError(msg)
        if statements[0].type != duckdb.StatementType.SELECT:
            msg = "read-only: only SELECT / WITH queries are allowed"
            raise KeelError(msg)
        with connect(kb) as con:
            # Newlines keep a trailing -- comment in the query from hiding the closing parenthesis.
            cur = con.execute(f"select * from (\n{query}\n) as q limit {int(limit)}")  # noqa: S608 - run only after the one-SELECT check above
            return [c[0] for c in cur.description], cur.fetchall()


def tables(kb: Kb) -> list[tuple[str, Columns]]:
    if not kb.db_path.exists():
        return []
    with _as_keel_errors(), connect(kb) as con:
        names = con.execute("select table_name from information_schema.tables order by 1")
        return [(name, con.execute(_COLUMNS, [name]).fetchall()) for (name,) in names.fetchall()]


def _source(con: "duckdb.DuckDBPyConnection", path: Path, sheet: str | None) -> str:
    if path.suffix.lower() == ".xlsx":
        con.execute("INSTALL excel; LOAD excel;")
        sheet_arg = f", sheet={_quote(sheet)}" if sheet else ""
        return f"read_xlsx({_quote(str(path))}, header=true{sheet_arg})"
    return f"read_csv_auto({_quote(str(path))})"


def load_table(kb: Kb, path: Path, table: str, sheet: str | None = None) -> tuple[Columns, int]:
    """Replace `table` with the rows of a CSV or Excel file."""
    name = _identifier(table)
    with _as_keel_errors(), connect(kb, read_only=False) as con:
        source = _source(con, path, sheet)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM {source}")  # noqa: S608 - quoted identifier and path
        columns = con.execute(_COLUMNS, [table]).fetchall()
        count = con.execute(f"select count(*) from {name}").fetchone()  # noqa: S608 - name is a quoted identifier
        return columns, count[0] if count else 0


def file_text(path: Path, sheet: str | None, rows: int) -> Iterator[str]:
    """Yield the column names, then every row of a CSV or Excel file, `rows` at a time, as text."""
    _require_duckdb()
    import duckdb

    with _as_keel_errors(), duckdb.connect() as con:
        result = con.execute(f"select * from {_source(con, path, sheet)}")  # noqa: S608 - path and sheet are quoted
        yield " ".join(c[0] for c in result.description)
        while batch := result.fetchmany(rows):
            yield "\n".join(" ".join("" if v is None else str(v) for v in r) for r in batch)


def drop_table(kb: Kb, table: str) -> None:
    with _as_keel_errors(), connect(kb, read_only=False) as con:
        con.execute(f"drop table if exists {_identifier(table)}")


def load_tables(kb: Kb, docs: list[Doc]) -> str:
    """Rebuild data/kb.duckdb from the raw files that data-dictionary cards name."""
    cards = [d for d in docs if d.type == "data-dictionary" and d.field("table")]
    if not cards:
        return "tables: none"
    if not has_duckdb():
        return "tables: skipped, duckdb not installed (run: uv tool install --force keel-kb)"
    return "tables: " + ", ".join(_reload(kb, card) for card in cards)


def _raw_file(kb: Kb, card: Doc) -> Path | None:
    """Return the first source of a card that is a file in this KB, or None."""
    paths = (kb.local_source(s) for s in card.items("sources"))
    return next((p for p in paths if p is not None and p.is_file()), None)


def _reload(kb: Kb, card: Doc) -> str:
    """Reload a card's table from its raw file; a table whose raw file is gone is dropped."""
    table, raw = card.field("table"), _raw_file(kb, card)
    if raw is None:
        if kb.db_path.exists():
            drop_table(kb, table)
        return f"{table} (no raw file)"
    _, count = load_table(kb, raw, table, card.field("sheet") or None)
    return f"{table} ({count} rows)"
