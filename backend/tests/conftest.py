"""Shared test environment setup."""

import os

# Tests use a deterministic ephemeral secret only inside the test process.
os.environ.setdefault("JWT_SECRET", "test-ephemeral-jwt-secret-not-for-production")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
