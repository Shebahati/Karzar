"""Unit tests for Alembic SEV1 rehearsal fingerprint helpers."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import pytest
from scripts.ops.alembic_sev1_fingerprints import (
    assert_fingerprints_unchanged,
    sha256_file_streaming,
)


def test_sha256_file_streaming_matches_hashlib():
    data = b"x" * (1024 * 1024 + 17)
    with tempfile.NamedTemporaryFile(delete=False) as handle:
        handle.write(data)
        path = handle.name
    try:
        expected = hashlib.sha256(data).hexdigest()
        assert sha256_file_streaming(path) == expected
    finally:
        Path(path).unlink(missing_ok=True)


def test_assert_fingerprints_unchanged_detects_drift():
    before = {"products_price_fingerprint": "aaa", "ast_rows": "1"}
    after = {"products_price_fingerprint": "bbb", "ast_rows": "1"}
    with pytest.raises(Exception, match="products_price_fingerprint"):
        assert_fingerprints_unchanged(before=before, after=after)
