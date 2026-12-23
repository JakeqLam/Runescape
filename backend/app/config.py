"""Shared application configuration constants (values unchanged from v0.5)."""
from __future__ import annotations

APP_VERSION = "0.4.1"

ALLOWED_ORIGINS = frozenset({
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:8000", "http://127.0.0.1:8000",
})

# Goblin click loop defaults
DEFAULT_GOBLIN_MIN_CONFIDENCE = 8.0
DEFAULT_GOBLIN_MIN_SIMILARITY = 0.0
DEFAULT_GOBLIN_COOLDOWN_MS = 10000
DEFAULT_GOBLIN_POLL_MS = 150
DEFAULT_GOBLIN_START_DELAY_MS = 0
