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
