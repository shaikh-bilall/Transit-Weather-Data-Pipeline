"""Makes tests/support.py importable from every test subfolder, and skips download retry pauses."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


import pytest  # noqa: E402

import support  # noqa: E402,F401  (puts the pipeline's packages on sys.path)
from utils import downloads  # noqa: E402


@pytest.fixture(autouse=True)
def no_retry_pause(monkeypatch):
    """Failed downloads are retried after a pause; tests shouldn't wait for it."""
    monkeypatch.setattr(downloads, "wait_before_retry", lambda seconds: None)
