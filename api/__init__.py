"""FastAPI service package for FMAP."""

from __future__ import annotations

import sys
from pathlib import Path

# When started as ``python api/main.py``, sys.path[0] is this ``api/`` directory, so ``import api``
# fails. Ensure the project root is on sys.path before any ``api.*`` submodule import (e.g. uvicorn reload).
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
