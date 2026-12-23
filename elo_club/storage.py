"""Where the data lives.

The app talks to a ``DBConnection``. Two storages provide one:

* ``SqliteStorage``: a SQLite file, for a laptop, a server or Docker.
* ``DurableObjectStorage``: the SQLite database inside a Cloudflare Durable Object.

Both return the same ``Row`` type and speak the same SQL, so nothing above this
module needs to know which one is active.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


class Row(dict):
    """A result row: a dict that also accepts a column position."""

    __slots__ = ()

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class Result:
    def __init__(self, rows: list[Row]):
        self._rows = rows
        self._position = 0

    def fetchone(self) -> Row | None:
        if self._position >= len(self._rows):
            return None
        row = self._rows[self._position]
        self._position += 1
        return row

    def fetchall(self) -> list[Row]:
        rows = self._rows[self._position:]
        self._position = len(self._rows)
        return rows

    def __iter__(self):
        return iter(self.fetchall())


class DBConnection:
    """Shared interface. Writes only last once ``commit`` is called."""

    after_commit = None
    # INSERT, UPDATE and DELETE statements so far. The public demo limits them per visitor.
    writes = 0

    def _count_write(self, sql: str) -> bool:
        is_write = sql.lstrip()[:6].upper() in {"INSERT", "UPDATE", "DELETE"}
        self.writes += is_write
        return is_write

    def execute(self, sql: str, params=()):
        raise NotImplementedError

    def executemany(self, sql: str, seq_of_params) -> None:
        for params in seq_of_params:
            self.execute(sql, params)

    def executescript(self, script: str) -> None:
        raise NotImplementedError

    def insert_and_get_id(self, sql: str, params=()) -> int:
        return self.execute(f"{sql.rstrip().rstrip(';')} RETURNING id", params).fetchall()[0]["id"]

    def defer_foreign_keys(self) -> None:
        self.execute("PRAGMA defer_foreign_keys = ON")

    def commit(self) -> None:
        self._commit()
        if self.after_commit is not None:
            self.after_commit(self)

    def _commit(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


def _dict_row(cursor, values) -> Row:
    return Row(zip([column[0] for column in cursor.description], values))


class SqliteConnection(DBConnection):
    def __init__(self, path: str):
        self.connection = sqlite3.connect(path, timeout=15)
        self.connection.row_factory = _dict_row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA journal_mode = WAL")

    def execute(self, sql: str, params=()):
        self._count_write(sql)
        return self.connection.execute(sql, params)

    def executescript(self, script: str) -> None:
        self.connection.executescript(script)

    def defer_foreign_keys(self) -> None:
        # The pragma only lasts for the open transaction, so make sure there is one.
        if not self.connection.in_transaction:
            self.connection.execute("BEGIN")
        super().defer_foreign_keys()

    def _commit(self) -> None:
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


class SqliteStorage:
    label = "SQLite file"

    def __init__(self, path: str):
        self.path = path

    @property
    def location(self) -> str:
        return str(Path(self.path).resolve())

    def connect(self) -> SqliteConnection:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        return SqliteConnection(self.path)


class DurableObjectConnection(DBConnection):
    """Wraps ``ctx.storage.sql``, which is synchronous.

    The Durable Object runs each request inside ``transactionSync`` (see
    ``cloudflare/app/src/entry.py``) and rolls back when ``uncommitted`` is still
    set at the end, which matches how the SQLite file behaves.
    """

    def __init__(self, storage: DurableObjectStorage):
        self.storage = storage

    def execute(self, sql: str, params=()):
        if self._count_write(sql):
            self.storage.uncommitted = True
        return Result(self.storage.run(sql, params))

    def executescript(self, script: str) -> None:
        self.storage.run(script)

    def _commit(self) -> None:
        self.storage.uncommitted = False

    def close(self) -> None:
        pass


class DurableObjectStorage:
    label = "Cloudflare Durable Object"
    location = "Cloudflare"

    def __init__(self, sql):
        from pyodide.ffi import jsnull

        self.sql = sql
        self.null = jsnull
        self.uncommitted = False

    def run(self, sql: str, params=()) -> list[Row]:
        bindings = []
        for value in params:
            if value is None:
                bindings.append(self.null)
            elif isinstance(value, bool):
                bindings.append(int(value))
            else:
                bindings.append(value)
        cursor = self.sql.exec(sql, *bindings)
        columns = cursor.columnNames.to_py()
        rows = cursor.raw().toArray().to_py()
        return [
            Row(zip(columns, (None if value is self.null else value for value in row)))
            for row in rows
        ]

    def connect(self) -> DurableObjectConnection:
        return DurableObjectConnection(self)
