"""Makes tests/support.py importable from every test subfolder."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
