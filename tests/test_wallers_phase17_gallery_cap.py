"""Phase 1.7: regression guard for the 30-image gallery cap.

This does not approve any specific Wallers image or authorize upload.
"""
import pytest

from app.core.constants import MAX_PRODUCT_IMAGES
from app.utils.image_validation import ensure_image_count_within_limit


def test_gallery_image_count_limit_30():
    assert MAX_PRODUCT_IMAGES == 30
    ensure_image_count_within_limit(0)
    ensure_image_count_within_limit(29)
    with pytest.raises(ValueError, match="at most 30"):
        ensure_image_count_within_limit(30)
