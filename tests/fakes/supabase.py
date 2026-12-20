"""In-memory stand-in for the Supabase client's table API, for tests at the HTTP seam.

Supports the query calls the services use: select, insert, update, delete, eq, neq,
in_, is_, order, limit and execute. Rows are plain dicts; inserted rows get an `id`
and `created_at` when missing. Unique keys can be declared per table to imitate
database constraints (a violation raises postgrest's APIError with code 23505).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from postgrest.exceptions import APIError


class FakeQuery:
    def __init__(self, db: "FakeSupabase", table: str):
        self._db = db
        self._table = table
        self._op = "select"
        self._payload: Any = None
        self._filters: List[Tuple[str, str, Any]] = []
        self._order: List[Tuple[str, bool]] = []
        self._limit: Optional[int] = None

    # building -------------------------------------------------------------
    def select(self, _columns: str = "*", **_kwargs):
        if self._op == "select":
            self._op = "select"
        return self

    def insert(self, data):
        self._op, self._payload = "insert", data
        return self

    def update(self, data: Dict[str, Any]):
        self._op, self._payload = "update", dict(data)
        return self

    def delete(self):
        self._op = "delete"
        return self

    def eq(self, column: str, value: Any):
        self._filters.append(("eq", column, value))
        return self

    def neq(self, column: str, value: Any):
        self._filters.append(("neq", column, value))
        return self

    def in_(self, column: str, values: Iterable[Any]):
        self._filters.append(("in", column, list(values)))
        return self

    def is_(self, column: str, value: Any):
        self._filters.append(("is", column, None if value in (None, "null") else value))
        return self

    def order(self, column: str, desc: bool = False, **_kwargs):
        self._order.append((column, bool(desc)))
        return self

    def limit(self, count: int):
        self._limit = count
        return self

    # running --------------------------------------------------------------
    def _matches(self, row: Dict[str, Any]) -> bool:
        for kind, column, value in self._filters:
            current = row.get(column)
            if kind == "eq" and str(current) != str(value):
                return False
            if kind == "neq" and str(current) == str(value):
                return False
            if kind == "in" and str(current) not in {str(v) for v in value}:
                return False
            if kind == "is" and current is not value:
                return False
        return True

    def execute(self):
        rows = self._db.tables.setdefault(self._table, [])
        if self._op == "insert":
            new_rows = [self._payload] if isinstance(self._payload, dict) else list(self._payload)
            inserted = []
            for raw in new_rows:
                row = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), **raw}
                self._db.check_unique(self._table, row)
                rows.append(row)
                inserted.append(dict(row))
            return SimpleNamespace(data=inserted, error=None)
        matched = [r for r in rows if self._matches(r)]
        if self._op == "update":
            for r in matched:
                r.update(self._payload)
            return SimpleNamespace(data=[dict(r) for r in matched], error=None)
        if self._op == "delete":
            self._db.tables[self._table] = [r for r in rows if r not in matched]
            return SimpleNamespace(data=[dict(r) for r in matched], error=None)
        for column, desc in reversed(self._order):
            matched.sort(key=lambda r: (r.get(column) is None, r.get(column)), reverse=desc)
        if self._limit is not None:
            matched = matched[: self._limit]
        return SimpleNamespace(data=[dict(r) for r in matched], error=None)


class FakeSupabase:
    def __init__(self, tables: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.tables: Dict[str, List[Dict[str, Any]]] = {k: [dict(r) for r in v] for k, v in (tables or {}).items()}
        self.unique_keys: Dict[str, List[Sequence[str]]] = {}

    def unique(self, table: str, *columns: str) -> "FakeSupabase":
        self.unique_keys.setdefault(table, []).append(columns)
        return self

    def check_unique(self, table: str, row: Dict[str, Any]) -> None:
        for columns in self.unique_keys.get(table, []):
            key = tuple(row.get(c) for c in columns)
            if any(tuple(r.get(c) for c in columns) == key for r in self.tables.get(table, [])):
                raise APIError({"message": "duplicate key value", "code": "23505", "hint": None, "details": None})

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)
