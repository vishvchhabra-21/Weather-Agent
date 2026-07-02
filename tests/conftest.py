"""
tests/conftest.py — test isolation.

Points the database at a throwaway temp file *before* config is imported, so the
test run never reads or mutates the real ``cwt_agent.db`` / simulation results.
"""
from __future__ import annotations

import os
import sys
import tempfile

# Project root on the path so ``import config`` / ``agents`` / ``db`` resolve.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Must be set before anything imports config.
_TEST_DB = os.path.join(tempfile.gettempdir(), "cwt_agent_test.db")
for suffix in ("", "-wal", "-shm"):
    try:
        os.remove(_TEST_DB + suffix)
    except OSError:
        pass
os.environ["DB_PATH"] = _TEST_DB
