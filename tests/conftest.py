import sys, os
from pathlib import Path

# Ensure project root and backend package are in path when running tests from subdirectory
ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / 'backend'
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# Default: enable authz unless overridden per-test
os.environ.setdefault("ENABLE_AUTHZ", "true")

import pytest


@pytest.fixture(autouse=True)
def _fresh_settings():
    """get_settings() is cached: clear it around every test so an env change in one test
    (e.g. ENABLE_AUTHZ=false) can't leak into the tests that run after it."""
    from core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
