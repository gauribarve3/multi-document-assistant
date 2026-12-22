"""Tests use a throwaway database and never call a paid AI service."""
import os
import sys
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update(
    DATABASE_URL=f"sqlite:///{_tmp}/test.db",
    CHROMA_DB_PATH=f"{_tmp}/chroma",
    SECRET_KEY="test-only",
    GEMINI_API_KEY="",
    OPENROUTER_API_KEY="",
)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
