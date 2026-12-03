import os
import tempfile
from pathlib import Path

_TEST_DATA_DIR = tempfile.mkdtemp(prefix="conversations-pytest-")
os.environ.setdefault("DATA_DIR", _TEST_DATA_DIR)
os.environ.setdefault("SECRET_KEY", "pytest-isolated-secret-key-at-least-32-bytes-long")
os.environ.setdefault("COOKIE_SECURE", "false")
Path(_TEST_DATA_DIR).mkdir(parents=True, exist_ok=True)
