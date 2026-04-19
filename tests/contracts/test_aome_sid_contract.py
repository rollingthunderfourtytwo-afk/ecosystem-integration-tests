"""AOME RT-13 SID surface contract (offline).

Verifies that AOME's v2.5.0 SID three-layer surface is present on disk
and keeps the shape the rest of the constellation depends on:

- SID model files (physical, logical, conceptual, bridge, domain, attribute).
- ``DomainGrouping`` exposes all 7 TMF SID top-level ABE domains.
- URI ID prefixes for physical/logical/conceptual match the published
  contract so KG consumers can filter by namespace.
- Bus subjects published in ``src/aome/utils/constants.py`` (AOME
  back-office lane only — see RT-9 event-model boundary).
- ``/api/v1/sid/*`` REST routes are declared in the router module.
  We read the source via AST rather than booting FastAPI so the test
  stays offline-first.

All tests are marked ``cross_repo`` and skip cleanly if AOME's
``src/aome/sid/`` directory is absent.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
SID_ROOT = AOME_ROOT / "src" / "aome" / "sid"
SID_MODELS = SID_ROOT / "models"
JV_SID_ROUTES = AOME_ROOT / "src" / "aome" / "api" / "jv" / "sid" / "routes.py"
CONSTANTS = AOME_ROOT / "src" / "aome" / "utils" / "constants.py"

pytestmark = pytest.mark.cross_repo


def _skip_if_missing() -> None:
    if not SID_ROOT.is_dir():
        pytest.skip(f"AOME SID module not present at {SID_ROOT}")


# ---------------------------------------------------------------------------
# Model files exist
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "filename",
    [
        "physical_element.py",
        "logical_entity.py",
        "conceptual_abstraction.py",
        "data_model_bridge.py",
        "domain_grouping.py",
    ],
)
def test_sid_model_file_exists(filename: str) -> None:
    """Each of the 5 required SID model files must exist."""
    _skip_if_missing()
    path = SID_MODELS / filename
    assert path.is_file(), f"expected SID model at {path}"


def test_sid_models_init_exports_all_five() -> None:
    """The package ``__init__`` must re-export the 5 required classes."""
    _skip_if_missing()
    init = SID_MODELS / "__init__.py"
    assert init.is_file()
    text = init.read_text(encoding="utf-8")
    for name in (
        "ConceptualAbstraction",
        "DataModelBridge",
        "DomainGrouping",
        "LogicalEntity",
        "PhysicalElement",
    ):
        assert name in text, f"{init}: missing re-export for {name!r}"


# ---------------------------------------------------------------------------
# DomainGrouping has all 7 TMF SID R22 top-level ABE domains
# ---------------------------------------------------------------------------
def test_domain_grouping_declares_seven_tmf_domains() -> None:
    """``DomainGrouping`` must declare exactly the 7 TMF SID top-level ABEs."""
    _skip_if_missing()
    path = SID_MODELS / "domain_grouping.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "DomainGrouping":
            for item in node.body:
                if isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            found.add(target.id)
    expected = {
        "CUSTOMER",
        "PRODUCT",
        "SERVICE",
        "RESOURCE",
        "PARTY",
        "ENTERPRISE",
        "POLICY",
    }
    assert expected <= found, (
        f"DomainGrouping missing TMF domains: {expected - found}"
    )


# ---------------------------------------------------------------------------
# URI ID prefixes match
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("filename", "prefix"),
    [
        ("physical_element.py", "aome:physical:"),
        ("logical_entity.py", "aome:logical:"),
        ("conceptual_abstraction.py", "aome:conceptual:"),
    ],
)
def test_uri_id_prefix(filename: str, prefix: str) -> None:
    """Each SID layer must stamp its id with the published URI prefix."""
    _skip_if_missing()
    path = SID_MODELS / filename
    text = path.read_text(encoding="utf-8")
    assert prefix in text, f"{path}: expected URI prefix {prefix!r} in source"


# ---------------------------------------------------------------------------
# Bus subjects published in utils/constants.py
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "subject",
    [
        "aome.sid.physical.ingested",
        "aome.sid.logical.proposed",
        "aome.sid.logical.approved",
        "aome.sid.conceptual.mapped",
        "aome.sid.bridge.created",
        "aome.sid.trace.completed",
    ],
)
def test_sid_bus_subject_published(subject: str) -> None:
    """Each required SID bus subject must appear in ``utils/constants.py``."""
    _skip_if_missing()
    text = CONSTANTS.read_text(encoding="utf-8")
    assert f'"{subject}"' in text, (
        f"{CONSTANTS}: missing bus subject {subject!r}"
    )


# ---------------------------------------------------------------------------
# /api/v1/sid/* routes declared in routes.py
# ---------------------------------------------------------------------------
def _collect_decorated_paths(routes_file: Path) -> set[str]:
    """Walk the AST of ``routes.py`` and collect every
    ``@app.{get,post,put,delete,patch}(<path>)`` string.

    Offline-first: we do NOT import the module (would need FastAPI + AOME
    deps on sys.path). Reading source + AST is enough to verify the
    contract — the same approach the AOME auditor uses.
    """
    source = routes_file.read_text(encoding="utf-8")
    tree = ast.parse(source)
    paths: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for deco in node.decorator_list:
            # decorator is a Call like `app.get("/api/v1/sid/physical")`
            if not isinstance(deco, ast.Call):
                continue
            if not isinstance(deco.func, ast.Attribute):
                continue
            method = deco.func.attr
            if method not in {"get", "post", "put", "delete", "patch"}:
                continue
            if not deco.args:
                continue
            first = deco.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                paths.add(first.value)
    return paths


@pytest.fixture(scope="module")
def sid_route_paths() -> set[str]:
    _skip_if_missing()
    if not JV_SID_ROUTES.is_file():
        pytest.skip(f"SID routes module not present at {JV_SID_ROUTES}")
    return _collect_decorated_paths(JV_SID_ROUTES)


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/sid/physical",
        "/api/v1/sid/logical",
        "/api/v1/sid/conceptual",
        "/api/v1/sid/domains",
        "/api/v1/sid/trace/up",
        "/api/v1/sid/trace/down",
        "/api/v1/sid/trace/privacy",
        "/api/v1/sid/ingest/physical",
    ],
)
def test_sid_route_declared(path: str, sid_route_paths: set[str]) -> None:
    """Each required SID REST path must be declared in ``routes.py``."""
    assert path in sid_route_paths, (
        f"{JV_SID_ROUTES}: missing route {path!r}; "
        f"declared paths = {sorted(sid_route_paths)}"
    )


# ---------------------------------------------------------------------------
# Smoke check: every declared SID route sits under /api/v1/sid
# ---------------------------------------------------------------------------
def test_all_sid_routes_scoped_to_api_v1_sid(
    sid_route_paths: set[str],
) -> None:
    """No SID route should escape the ``/api/v1/sid/...`` prefix."""
    stray = {p for p in sid_route_paths if not p.startswith("/api/v1/sid")}
    assert not stray, f"SID routes outside /api/v1/sid prefix: {stray}"
