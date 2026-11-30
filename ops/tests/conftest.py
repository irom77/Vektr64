import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest

from vektr_ops.store import LocalStore


@pytest.fixture
def store(tmp_path):
    """A local store in a temporary directory."""
    return LocalStore(tmp_path / "store")
