"""In-memory stand-in for the Supabase client's table API, for tests at the HTTP seam.

Supports the query calls the services use: select (with ``count="exact"``), insert,
update, delete, eq, neq, gt, gte, lt, lte, in_, is_, contains (array columns), or_
(PostgREST syntax, including nested ``and(...)`` and ``like``/``ilike`` patterns), order,
limit, single, maybe_single and execute. Rows are plain
dicts; inserted rows get an ``id`` and ``created_at`` when missing, plus any column
defaults declared with ``defaults(table, column=value)``.

``rpc`` calls the database's functions, mirrored in ``tests/fakes/db_functions.py``;
``function(name, fn)`` replaces one, where ``fn(db, params)`` returns the result data.
A function runs like a transaction: if it raises, every table is put back as it was.

Unique keys can be declared per table to imitate database constraints, optionally
only for rows matching a predicate (a partial unique index). A violation raises
postgrest's APIError with code 23505, like the real client.
"""

from __future__ import annotations

import copy
import re
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from postgrest.exceptions import APIError

from tests.fakes.db_functions import DATABASE_FUNCTIONS

Row = Dict[str, Any]
Predicate = Callable[[Row], bool]


# value comparison -----------------------------------------------------------

def _as_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and len(value) >= 10 and value[4:5] == "-":
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def _comparable(a: Any, b: Any) -> Tuple[Any, Any]:
    """Bring two values to one comparable type: numbers, then timestamps, then text."""
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        try:
            return a, float(b)
        except (TypeError, ValueError):
            pass
    da, db = _as_datetime(a), _as_datetime(b)
    if da is not None and db is not None:
        return da, db
    return str(a), str(b)


def _like(current: Any, pattern: str, ignore_case: bool) -> bool:
    """SQL LIKE: % is any run, _ is one character, a backslash makes the next one literal."""
    out, chars = [], iter(pattern)
    for ch in chars:
        if ch == "\\":
            out.append(re.escape(next(chars, "")))
        elif ch == "%":
            out.append(".*")
        elif ch == "_":
            out.append(".")
        else:
            out.append(re.escape(ch))
    flags = re.S | (re.I if ignore_case else 0)
    return re.fullmatch("".join(out), str(current), flags) is not None


def _compare(op: str, current: Any, value: Any) -> bool:
    if op in ("like", "ilike"):
        return current is not None and _like(current, str(value), op == "ilike")
    if op == "eq":
        if current is None:
            return False
        da, db = _as_datetime(current), _as_datetime(value)
        if da is not None and db is not None and not isinstance(current, (int, float)):
            return da == db  # one instant, however it is written
        return str(current) == str(value)
    if op == "neq":
        return str(current) != str(value)
    if op == "is":
        return current is None if value in (None, "null") else current is value
    if current is None:
        return False
    a, b = _comparable(current, value)
    return {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[op]


# PostgREST or=(...) parsing -------------------------------------------------

def _split_top_level(text: str) -> List[str]:
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return [p.strip() for p in parts if p.strip()]


def _parse_condition(text: str) -> Predicate:
    for group, combine in (("and(", all), ("or(", any)):
        if text.startswith(group) and text.endswith(")"):
            inner = [_parse_condition(p) for p in _split_top_level(text[len(group):-1])]
            return lambda row, inner=inner, combine=combine: combine(p(row) for p in inner)
    column, op, value = text.split(".", 2)
    if len(value) >= 2 and value[0] == value[-1] == '"':
        # PostgREST's quoting inside a filter list: \" and \\ are escapes.
        value = value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if op not in {"eq", "neq", "gt", "gte", "lt", "lte", "is", "like", "ilike"}:
        raise ValueError(f"fake supabase: unsupported or_ operator {op!r}")
    if op == "is" and value == "null":
        value = None
    return lambda row: _compare(op, row.get(column), value)


def parse_or(expression: str) -> Predicate:
    """Turn a PostgREST ``or_`` argument (``a.lt.1,and(a.eq.1,id.lt.x)``) into a predicate."""
    conditions = [_parse_condition(p) for p in _split_top_level(expression)]
    return lambda row: any(c(row) for c in conditions)


# query ------------------------------------------------------------------------

class FakeQuery:
    def __init__(self, db: "FakeSupabase", table: str):
        self._db = db
        self._table = table
        self._op = "select"
        self._payload: Any = None
        self._filters: List[Predicate] = []
        self._order: List[Tuple[str, bool]] = []
        self._limit: Optional[int] = None
        self._offset = 0
        self._count: Optional[str] = None
        self._single: Optional[str] = None  # "single" | "maybe_single"

    # building -------------------------------------------------------------
    def select(self, _columns: str = "*", count: Optional[str] = None, **_kwargs):
        self._count = count
        return self

    def insert(self, data):
        self._op, self._payload = "insert", data
        return self

    def upsert(self, data, on_conflict: str = "", **_kwargs):
        """Like Postgres: rows matching ``on_conflict`` columns (default: id) are updated, others inserted."""
        self._op, self._payload = "upsert", data
        self._conflict = [c.strip() for c in on_conflict.split(",") if c.strip()] or ["id"]
        return self

    def update(self, data: Row):
        self._op, self._payload = "update", dict(data)
        return self

    def delete(self):
        self._op = "delete"
        return self

    @property
    def not_(self):
        """Negate the next filter, like ``query.not_.is_("col", "null")``."""
        self._negate_next = True
        return self

    def _push(self, predicate):
        if getattr(self, "_negate_next", False):
            self._negate_next = False
            inner = predicate
            predicate = lambda row: not inner(row)  # noqa: E731
        self._filters.append(predicate)
        return self

    def _add(self, op: str, column: str, value: Any):
        return self._push(lambda row: _compare(op, row.get(column), value))

    def eq(self, column: str, value: Any):
        return self._add("eq", column, value)

    def neq(self, column: str, value: Any):
        return self._add("neq", column, value)

    def gt(self, column: str, value: Any):
        return self._add("gt", column, value)

    def gte(self, column: str, value: Any):
        return self._add("gte", column, value)

    def lt(self, column: str, value: Any):
        return self._add("lt", column, value)

    def lte(self, column: str, value: Any):
        return self._add("lte", column, value)

    def is_(self, column: str, value: Any):
        return self._add("is", column, None if value in (None, "null") else value)

    def in_(self, column: str, values: Iterable[Any]):
        wanted = {str(v) for v in values}
        return self._push(lambda row: str(row.get(column)) in wanted)

    def contains(self, column: str, values: Iterable[Any]):
        """Array column holds every one of ``values`` (PostgREST ``cs``)."""
        wanted = list(values)
        return self._push(lambda row: all(v in (row.get(column) or []) for v in wanted))

    def or_(self, expression: str, **_kwargs):
        self._filters.append(parse_or(expression))
        return self

    def order(self, column: str, desc: bool = False, **_kwargs):
        self._order.append((column, bool(desc)))
        return self

    def range(self, start: int, end: int):
        """Rows ``start``..``end`` inclusive (PostgREST paging)."""
        self._offset, self._limit = start, end - start + 1
        return self

    def limit(self, count: int):
        self._limit = count
        return self

    def single(self):
        self._single = "single"
        return self

    def maybe_single(self):
        self._single = "maybe_single"
        return self

    # running --------------------------------------------------------------
    def _matches(self, row: Row) -> bool:
        return all(f(row) for f in self._filters)

    def _result(self, data: Any, count: Optional[int] = None):
        return SimpleNamespace(data=data, error=None, count=count)

    def execute(self):
        rows = self._db.tables.setdefault(self._table, [])
        if self._op == "insert":
            new_rows = [self._payload] if isinstance(self._payload, dict) else list(self._payload)
            inserted = []
            for raw in new_rows:
                row = self._db.new_row(self._table, raw)
                self._db.check_unique(self._table, row)
                rows.append(row)
                inserted.append(dict(row))
            return self._result(inserted)
        if self._op == "upsert":
            out = []
            for raw in [self._payload] if isinstance(self._payload, dict) else list(self._payload):
                hit = None
                if all(raw.get(c) is not None for c in self._conflict):
                    hit = next((r for r in rows if all(r.get(c) == raw.get(c) for c in self._conflict)), None)
                if hit is not None:
                    self._db.check_unique(self._table, {**hit, **raw}, ignore=hit)
                    hit.update(raw)
                    out.append(dict(hit))
                else:
                    row = self._db.new_row(self._table, raw)
                    self._db.check_unique(self._table, row)
                    rows.append(row)
                    out.append(dict(row))
            return self._result(out)
        matched = [r for r in rows if self._matches(r)]
        if self._op == "update":
            for r in matched:
                self._db.check_unique(self._table, {**r, **self._payload}, ignore=r)
                r.update(self._payload)
            return self._result([dict(r) for r in matched])
        if self._op == "delete":
            self._db.tables[self._table] = [r for r in rows if r not in matched]
            return self._result([dict(r) for r in matched])

        total = len(matched) if self._count == "exact" else None
        for column, desc in reversed(self._order):
            matched.sort(key=lambda r: (r.get(column) is None, _sort_key(r.get(column))), reverse=desc)
        if self._limit is not None:
            matched = matched[self._offset : self._offset + self._limit]
        data = [dict(r) for r in matched]
        if self._single == "single":
            if len(data) != 1:
                # The real client raises PGRST116 when the row count isn't exactly one.
                raise APIError({"message": "JSON object requested, multiple (or no) rows returned",
                                "code": "PGRST116", "hint": None, "details": None})
            return self._result(data[0], total)
        if self._single == "maybe_single":
            return self._result(data[0] if data else None, total)
        return self._result(data, total)


def _sort_key(value: Any) -> Any:
    parsed = _as_datetime(value)
    if parsed is not None:
        return parsed.timestamp()
    return value


class FakeSupabase:
    def __init__(self, tables: Optional[Dict[str, List[Row]]] = None):
        self.tables: Dict[str, List[Row]] = {k: [dict(r) for r in v] for k, v in (tables or {}).items()}
        self.unique_keys: Dict[str, List[Tuple[Sequence[str], Optional[Predicate]]]] = {}
        self.column_defaults: Dict[str, Dict[str, Any]] = {}
        self.functions: Dict[str, Callable[["FakeSupabase", Dict[str, Any]], Any]] = dict(DATABASE_FUNCTIONS)

    def defaults(self, table: str, **values: Any) -> "FakeSupabase":
        """Declare column defaults the database fills on insert (callables are called per row)."""
        self.column_defaults.setdefault(table, {}).update(values)
        return self

    def new_row(self, table: str, raw: Row) -> Row:
        now = datetime.now(timezone.utc).isoformat()
        filled = {k: (v() if callable(v) else v) for k, v in self.column_defaults.get(table, {}).items()}
        return {"id": str(uuid.uuid4()), "created_at": now, **filled, **raw}

    def unique(self, table: str, *columns: str, where: Optional[Predicate] = None) -> "FakeSupabase":
        """Declare a unique key; ``where`` limits it to matching rows (a partial index)."""
        self.unique_keys.setdefault(table, []).append((columns, where))
        return self

    def check_unique(self, table: str, row: Row, ignore: Optional[Row] = None) -> None:
        for columns, where in self.unique_keys.get(table, []):
            if where is not None and not where(row):
                continue
            key = tuple(row.get(c) for c in columns)
            for other in self.tables.get(table, []):
                if other is ignore or (where is not None and not where(other)):
                    continue
                if tuple(other.get(c) for c in columns) == key:
                    raise APIError({"message": "duplicate key value", "code": "23505", "hint": None, "details": None})

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)

    def function(self, name: str, fn: Callable[["FakeSupabase", Dict[str, Any]], Any]) -> "FakeSupabase":
        """Replace (or add) a database function for ``rpc``; ``fn(db, params)`` returns its data."""
        self.functions[name] = fn
        return self

    def rpc(self, name: str, params: Optional[Dict[str, Any]] = None):
        db = self

        class _Call:
            def execute(self):
                if name not in db.functions:
                    raise APIError({"message": f"function {name} not declared", "code": "PGRST202",
                                    "hint": None, "details": None})
                saved = copy.deepcopy(db.tables)
                try:
                    data = db.functions[name](db, dict(params or {}))
                except Exception:
                    db.tables = saved
                    raise
                return SimpleNamespace(data=data, error=None, count=None)

        return _Call()
