"""Test setup: lets the app's settings load without a backend/.env file.

These tests only exercise pure functions and fakes; nothing connects to
Postgres, Qdrant or any model provider. Real environment values win.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/test")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("EMBEDDING_PROVIDER", "local")
