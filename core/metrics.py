"""Lightweight in-memory metrics collection.
Not production-grade (single-process). Replace with Prometheus lib later.
"""
from __future__ import annotations
import threading, time
from typing import Dict

_LOCK = threading.Lock()
_COUNTERS: Dict[str, int] = {}
_START = time.time()

def inc(name: str, value: int = 1):
    with _LOCK:
        _COUNTERS[name] = _COUNTERS.get(name, 0) + value

def snapshot() -> Dict[str, int]:
    with _LOCK:
        return dict(_COUNTERS)

def render_prometheus() -> str:
    lines = [
        "# HELP app_uptime_seconds Uptime in seconds",
        "# TYPE app_uptime_seconds gauge",
        f"app_uptime_seconds {{}} {int(time.time()-_START)}",
    ]
    for k, v in sorted(snapshot().items()):
        metric = k.replace('-', '_')
        lines.append(f"# TYPE {metric} counter")
        lines.append(f"{metric} {{}} {v}")
    return "\n".join(lines) + "\n"

__all__ = ["inc", "render_prometheus"]
