"""Pure stdlib tests for DASQUA SKU/image variant safety (no DB/API)."""
import ast
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from scripts.dasqua_image_identity import (
    DASQUA_CODE_PATTERN,
    has_exact_model_in_title,
    has_one_exact_model,
    preserve_dasqua_code,
)

ROOT = Path(__file__).resolve().parents[1]


def extracted_namespace(file_name: str, names: set[str], compiled_constants: set[str]):
    tree = ast.parse((ROOT / "scripts" / file_name).read_text(encoding="utf-8"))
    nodes = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in compiled_constants for t in node.targets
        ):
            nodes.append(node)
    namespace = {
        "re": re,
        "unquote": unquote,
        "urlparse": urlparse,
        "DASQUA_CODE_PATTERN": DASQUA_CODE_PATTERN,
        "preserve_dasqua_code": preserve_dasqua_code,
        "has_one_exact_model": has_one_exact_model,
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(file_name), "exec"), namespace)
    return namespace


def test_preserve_suffixes_never_collapses_variants():
    for value, expected in [
        ("4111-8102", "4111-8102"),
        ("4111-8102-A", "4111-8102-A"),
        ("4111-8102a", "4111-8102A"),
        ("4210-2125-A", "4210-2125-A"),
    ]:
        assert preserve_dasqua_code(value) == expected
    assert preserve_dasqua_code("4111-8102-A") != preserve_dasqua_code("4111-8102")
    assert preserve_dasqua_code(" 4111 - 8102 - A ") == "4111-8102-A"


def test_exact_title_requires_unique_matching_model_code():
    assert has_one_exact_model("DASQUA Disc Micrometer Model 4111-8102", "4111-8102")
    assert has_one_exact_model("DASQUA Micrometer 4111-8102-A", "4111-8102-A")
    assert not has_exact_model_in_title("DASQUA 4111-8102-A", "4111-8102")
    assert not has_exact_model_in_title("DASQUA 4111-8102A", "4111-8102")
    assert not has_one_exact_model("DASQUA 4111-8102, 4111-8108 family image", "4111-8102")
    assert not has_one_exact_model("DASQUA 4111-8102 and 4210-2125", "4111-8102")
    assert not has_one_exact_model("DASQUA no model code", "4111-8102")


def test_official_importer_extracts_suffix_but_does_not_assign_base_identity():
    ns = extracted_namespace(
        "import_dasqua_images_from_official.py",
        {"normalize_code", "extract_primary_code"},
        {"CODE_RE", "TITLE_DASQUA_RE", "ITEM_NUMBER_RE"},
    )
    get = ns["extract_primary_code"]
    assert ns["normalize_code"]("4111-8102-A") == "4111-8102-A"
    assert get("Dasqua 4111-8102-A Disc Micrometer", "https://dasquatools.com/item") == "4111-8102-A"
    assert get("Dasqua 4111-8102 Disc Micrometer", "https://dasquatools.com/item") == "4111-8102"
    assert get("Regular title", "https://dasquatools.com/product/dasqua-4111-8102-a") == "4111-8102-A"
    assert get("Dasqua product", "https://dasquatools.com/item", "Item Number: 4111-8102-A") == "4111-8102-A"


def test_shopmill_prevents_suffix_equivalence_in_every_matching_path():
    ns = extracted_namespace(
        "import_shopmill_brand_images.py",
        {"normalize_token", "normalize_dasqua_code", "extract_models",
         "find_by_sku_in_title", "catalog_match_keys"},
        {"MODEL_RE"},
    )
    assert ns["normalize_dasqua_code"]("4111-8102-A") == "4111-8102-A"
    assert "4111-8102-A" in ns["extract_models"]("DASQUA 4111-8102-A")
    assert "4111-8102" not in ns["extract_models"]("DASQUA 4111-8102-A")
    assert ns["catalog_match_keys"]("4111-8102","DASQUA 4111-8102-A","dasqua") == ["4111-8102"]
    pages = [
        {"id": 1, "name": "DASQUA 4111-8102-A disc", "image_url": "https://example.com/a.jpg"},
    ]
    match = ns["find_by_sku_in_title"]
    assert match(pages, "4111-8102", ("dasqua",), strict_dasqua=True) is None
    pages.append({"id": 2, "name": "DASQUA 4111-8102 disc", "image_url": "https://example.com/b.jpg"})
    assert match(pages, "4111-8102", ("dasqua",), strict_dasqua=True)["id"] == 2
    pages.append({"id": 3, "name": "DASQUA 4111-8102, 4111-8108", "image_url": "https://example.com/c.jpg"})
    assert match(pages, "4111-8108", ("dasqua",), strict_dasqua=True) is None


def test_shopmill_dasqua_source_validation_is_present():
    text = (ROOT / "scripts/import_shopmill_brand_images.py").read_text(encoding="utf-8")
    assert 'brand_key == "dasqua" and not has_one_exact_model(' in text
    assert 'strict_dasqua=(brand_key == "dasqua")' in text
    assert "dasqua_exact_variant_identity_not_verified" in text
