"""Read every row of a query, past PostgREST's 1,000-row cap."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

PAGE_SIZE = 1000  # PostgREST returns at most 1,000 rows per request
IN_CHUNK = 100  # ids per `in.(...)` filter, keeping URLs short


def read_all(make_query: Callable[[], Any]) -> List[Dict[str, Any]]:
    """All rows, page by page. ``make_query`` builds a fresh query for each page; rows are ordered by ``id``."""
    rows: List[Dict[str, Any]] = []
    while True:
        page = make_query().order("id").range(len(rows), len(rows) + PAGE_SIZE - 1).execute().data or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows


def read_all_in(make_query: Callable[[], Any], column: str, values: List[Any]) -> List[Dict[str, Any]]:
    """All rows whose ``column`` is one of ``values``, in chunks of ``IN_CHUNK`` ids."""
    rows: List[Dict[str, Any]] = []
    unique = list(dict.fromkeys(values))
    for start in range(0, len(unique), IN_CHUNK):
        chunk = unique[start:start + IN_CHUNK]
        rows.extend(read_all(lambda: make_query().in_(column, chunk)))
    return rows
