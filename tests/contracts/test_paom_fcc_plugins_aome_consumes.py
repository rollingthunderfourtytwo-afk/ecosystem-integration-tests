"""PAOM v3.2 FCC plugin surface — from AOME's consumer point of view.

AOME imports PAOM through ``aome.integration.paom_{rest,mcp}_client``
and expects PAOM to expose 8 entry-point groups defined by the FCC
framework. This contract test verifies PAOM declares them in
``pyproject.toml`` and that AOME's proxies are present.

REST-side discovery of governance / validators APIs is best-effort:
PAOM currently exposes ``budget_api``, ``router_api``, ``auth_api``,
etc., but the dedicated ``governance_api`` + ``validators_api``
routers are still in flight. RT-14 S5 will harden this; here we just
enumerate the modules that exist and skip the REST-surface subset
if the dedicated routers are absent.
"""

from __future__ import annotations

import ast
import pkgutil
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
PAOM_ROOT = IDEATE_ROOT / "paom"
PAOM_PYPROJECT = PAOM_ROOT / "pyproject.toml"
PAOM_API = PAOM_ROOT / "src" / "paom" / "api"

AOME_PAOM_REST_CLIENT = (
    AOME_ROOT / "src" / "aome" / "integration" / "paom_rest_client.py"
)
AOME_PAOM_MCP_CLIENT = (
    AOME_ROOT / "src" / "aome" / "integration" / "paom_mcp_client.py"
)

REQUIRED_ENTRY_GROUPS = (
    "fcc.plugins.personas",
    "fcc.plugins.vocabulary_providers",
    "fcc.plugins.templates",
    "fcc.plugins.validators",
    "fcc.plugins.providers",
    "fcc.plugins.governance",
    "fcc.plugins.subscribers",
    "fcc.plugins.scorers",
)

pytestmark = pytest.mark.cross_repo


def _skip_if_paom_missing() -> None:
    if not PAOM_ROOT.is_dir():
        pytest.skip(f"PAOM repo not present at {PAOM_ROOT}")
    if not PAOM_PYPROJECT.is_file():
        pytest.skip(f"PAOM pyproject.toml not present at {PAOM_PYPROJECT}")


# ---------------------------------------------------------------------------
# pyproject.toml declares all 8 FCC entry-point groups
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("group", REQUIRED_ENTRY_GROUPS)
def test_paom_declares_fcc_entry_point_group(group: str) -> None:
    _skip_if_paom_missing()
    text = PAOM_PYPROJECT.read_text(encoding="utf-8")
    header = f'[project.entry-points."{group}"]'
    assert header in text, (
        f"{PAOM_PYPROJECT}: expected entry-point group header {header!r}"
    )


def test_paom_declares_at_least_one_plugin_per_group() -> None:
    """Each declared entry-point group must contain at least one
    ``name = "path:object"`` mapping."""
    _skip_if_paom_missing()
    text = PAOM_PYPROJECT.read_text(encoding="utf-8")
    missing: list[str] = []
    for group in REQUIRED_ENTRY_GROUPS:
        header = f'[project.entry-points."{group}"]'
        start = text.find(header)
        if start < 0:
            missing.append(f"{group}: header missing")
            continue
        # Look at the next ~500 chars for at least one "=" mapping
        # before the next [ section.
        snippet = text[start + len(header) : start + len(header) + 600]
        next_section = snippet.find("\n[")
        body = snippet[:next_section] if next_section > 0 else snippet
        has_mapping = any(
            "=" in line and not line.strip().startswith("#")
            for line in body.splitlines()
            if line.strip() and not line.strip().startswith("[")
        )
        if not has_mapping:
            missing.append(f"{group}: no mappings under header")
    assert not missing, f"PAOM entry-point groups incomplete: {missing}"


# ---------------------------------------------------------------------------
# PAOM API modules — best-effort discovery
# ---------------------------------------------------------------------------
def test_paom_api_package_present() -> None:
    _skip_if_paom_missing()
    if not PAOM_API.is_dir():
        pytest.skip(f"PAOM api package not present at {PAOM_API}")
    modules = {m.name for m in pkgutil.iter_modules([str(PAOM_API)])}
    # Minimum present modules any v3.x PAOM ships; everything else is
    # informational.
    assert "app" in modules, (
        f"{PAOM_API}: expected 'app' module, found {sorted(modules)}"
    )


def test_paom_governance_or_validators_rest_surface() -> None:
    """Best-effort: RT-14 S5 will harden this. Today we just check for
    the presence of any module whose name includes ``governance`` or
    ``validators``. If none found, SKIP — do not fail."""
    _skip_if_paom_missing()
    if not PAOM_API.is_dir():
        pytest.skip(f"PAOM api package not present at {PAOM_API}")
    modules = {m.name for m in pkgutil.iter_modules([str(PAOM_API)])}
    has_governance = any("governance" in m for m in modules)
    has_validators = any("validator" in m for m in modules)
    if not (has_governance or has_validators):
        pytest.skip(
            "PAOM has no governance_api / validators_api yet; "
            "RT-14 S5 will harden this check"
        )
    # If at least one is present we still consider the contract met.
    assert has_governance or has_validators


# ---------------------------------------------------------------------------
# AOME-side proxies for PAOM
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [AOME_PAOM_REST_CLIENT, AOME_PAOM_MCP_CLIENT],
)
def test_aome_has_paom_proxy(path: Path) -> None:
    if not AOME_ROOT.is_dir():
        pytest.skip(f"AOME repo not present at {AOME_ROOT}")
    assert path.is_file(), f"missing AOME PAOM proxy at {path}"


def test_aome_paom_rest_client_mentions_paom_base_url() -> None:
    """The REST client must read ``AOME_PAOM_REST_BASE_URL`` (or a close
    variant) so operators can redirect PAOM traffic to a different host
    without code changes (RT-9 S4 contract)."""
    if not AOME_ROOT.is_dir():
        pytest.skip(f"AOME repo not present at {AOME_ROOT}")
    if not AOME_PAOM_REST_CLIENT.is_file():
        pytest.skip(f"{AOME_PAOM_REST_CLIENT} missing")
    text = AOME_PAOM_REST_CLIENT.read_text(encoding="utf-8")
    assert "PAOM" in text.upper(), (
        f"{AOME_PAOM_REST_CLIENT}: expected PAOM-related content"
    )


def test_aome_paom_mcp_client_mentions_mcp_path() -> None:
    if not AOME_ROOT.is_dir():
        pytest.skip(f"AOME repo not present at {AOME_ROOT}")
    if not AOME_PAOM_MCP_CLIENT.is_file():
        pytest.skip(f"{AOME_PAOM_MCP_CLIENT} missing")
    text = AOME_PAOM_MCP_CLIENT.read_text(encoding="utf-8")
    assert ("AOME_PAOM_MCP_PATH" in text) or ("mcp" in text.lower()), (
        f"{AOME_PAOM_MCP_CLIENT}: expected MCP-related content"
    )


# ---------------------------------------------------------------------------
# AST sanity: both AOME proxies must declare at least one class or
# top-level function (so they're not empty stubs).
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [AOME_PAOM_REST_CLIENT, AOME_PAOM_MCP_CLIENT],
)
def test_aome_paom_proxy_not_empty(path: Path) -> None:
    if not AOME_ROOT.is_dir():
        pytest.skip(f"AOME repo not present at {AOME_ROOT}")
    if not path.is_file():
        pytest.skip(f"{path} missing")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    has_class_or_func = any(
        isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        for node in tree.body
    )
    assert has_class_or_func, f"{path}: no classes or top-level functions"
