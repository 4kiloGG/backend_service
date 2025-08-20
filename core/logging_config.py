import logging, sys, json, time
from typing import Any, Dict

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:  # type: ignore[override]
        base: Dict[str, Any] = {
            "ts": int(time.time()*1000),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            base["exc_info"] = self.formatException(record.exc_info)
        for key, value in getattr(record, 'extra', {}).items():
            if key not in base:
                base[key] = value
        return json.dumps(base, ensure_ascii=False)

def configure_logging(json: bool = True, level: str = "INFO"):
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(level)
    handler = logging.StreamHandler(sys.stdout)
    fmt: logging.Formatter
    if json:
        fmt = JsonFormatter()
    else:
        fmt = logging.Formatter('[%(asctime)s] %(levelname)s %(name)s: %(message)s')
    handler.setFormatter(fmt)
    root.addHandler(handler)

__all__ = ["configure_logging"]
