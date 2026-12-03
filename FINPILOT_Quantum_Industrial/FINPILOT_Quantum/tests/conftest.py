import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolate test runs from the developer's local finpilot.db and live Gemini API key
_TEST_DB = Path(tempfile.gettempdir()) / f"finpilot_test_{os.getpid()}.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB.as_posix()}")
os.environ["GEMINI_API_KEY"] = ""
os.environ.setdefault("DISABLE_RATE_LIMIT", "1")
