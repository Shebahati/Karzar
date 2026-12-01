"""Lossless DASQUA model identity for image matching.

Do not turn 4111-8102-A into 4111-8102: they may represent different
product variants. Identity matching is intentionally fail-closed.
"""
from __future__ import annotations

import re

DASQUA_CODE_PATTERN = r"[0-9]{3,5}-[0-9]{3,5}(?:-[A-Za-z0-9]+|[A-Za-z])?"
_EXACT_CODE = re.compile(rf"^{DASQUA_CODE_PATTERN}$", re.IGNORECASE)


def preserve_dasqua_code(value: str) -> str:
    """Whitespace/case normalization ONLY; never remove a model suffix."""
    text = re.sub(r"\\s+", "", (value or "").strip().upper())
    return text


def has_exact_model_in_title(title: str, sku: str) -> bool:
    """Exact code token, rejecting an extra -A, A, B or other suffix."""
    normalized = preserve_dasqua_code(sku)
    if not _EXACT_CODE.fullmatch(normalized):
        return False
    return bool(
        re.search(
            rf"(?<![A-Za-z0-9-]){re.escape(normalized)}(?![A-Za-z0-9-])",
            title or "",
            re.IGNORECASE,
        )
    )


def has_one_exact_model(title: str, sku: str) -> bool:
    """A seller's family/model collage is not an exact SKU photo."""
    normalized = preserve_dasqua_code(sku)
    if not has_exact_model_in_title(title, sku):
        return False
    models = {
        preserve_dasqua_code(m.group(0))
        for m in re.finditer(rf"(?<![A-Za-z0-9-]){DASQUA_CODE_PATTERN}(?![A-Za-z0-9-])", title or "", re.I)
    }
    return models == {normalized}
