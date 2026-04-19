"""AOME ↔ Distiller bidirectional bridge contract (offline).

Verifies that both sides of the bridge advertise the same surface:

- AOME side:
  - ``src/aome/bridge/distiller_bridge.py`` exports ``DistillerAOMEBridge``.
  - ``src/aome/integration/distiller_handlers.py`` is present (subscribers).
  - ``src/aome/integration/distiller_{rest,mcp}_client.py`` are present.
  - Bus subjects in ``src/aome/utils/constants.py``.

- Distiller side:
  - ``backend/app/aome/routes.py`` declares ``/api/v1/aome/*`` routes:
    phrases, categories, mappings, stats (plus phrases/search, which
    is informative — not required here).
  - Skip cleanly if the Distiller repo is missing on disk (it lives
    under ``TechnologyArchitecture/Ideate/crucible/distiller_ex``,
    not under ``Technology/Software/Ideate/``).

- Reserves a ``test_live_loader_round_trip`` placeholder marked
  ``requires_distiller_live`` — RT-14 S4 activates it.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
BRIDGE_MODULE = AOME_ROOT / "src" / "aome" / "bridge" / "distiller_bridge.py"
HANDLERS_MODULE = (
    AOME_ROOT / "src" / "aome" / "integration" / "distiller_handlers.py"
)
REST_CLIENT = (
    AOME_ROOT / "src" / "aome" / "integration" / "distiller_rest_client.py"
)
MCP_CLIENT = (
    AOME_ROOT / "src" / "aome" / "integration" / "distiller_mcp_client.py"
)
CONSTANTS = AOME_ROOT / "src" / "aome" / "utils" / "constants.py"

# Distiller lives in the TechnologyArchitecture parallel tree, not under
# Ideate/Technology/Software/Ideate/. Resolve from the absolute path on
# disk so this contract test is robust across checkout layouts.
DISTILLER_ROOT = Path(
    "/mnt/d/VirtualDataRoom/TechnologyArchitecture/Ideate/crucible/distiller_ex"
)
DISTILLER_ROUTES = DISTILLER_ROOT / "backend" / "app" / "aome" / "routes.py"


def _skip_if_aome_missing() -> None:
    if not BRIDGE_MODULE.is_file():
        pytest.skip(f"AOME distiller bridge not present at {BRIDGE_MODULE}")


def _skip_if_distiller_missing() -> None:
    if not DISTILLER_ROOT.is_dir():
        pytest.skip(f"Distiller repo not present at {DISTILLER_ROOT}")


# ---------------------------------------------------------------------------
# AOME side
# ---------------------------------------------------------------------------
@pytest.mark.cross_repo
def test_aome_bridge_module_exists() -> None:
    _skip_if_aome_missing()
    assert BRIDGE_MODULE.is_file()


@pytest.mark.cross_repo
def test_aome_bridge_exports_distiller_aome_bridge() -> None:
    _skip_if_aome_missing()
    tree = ast.parse(BRIDGE_MODULE.read_text(encoding="utf-8"))
    classes = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    }
    assert "DistillerAOMEBridge" in classes, (
        f"{BRIDGE_MODULE}: missing class DistillerAOMEBridge; "
        f"found {sorted(classes)}"
    )


@pytest.mark.cross_repo
def test_aome_distiller_handlers_module_exists() -> None:
    _skip_if_aome_missing()
    assert HANDLERS_MODULE.is_file(), f"missing {HANDLERS_MODULE}"


@pytest.mark.cross_repo
@pytest.mark.parametrize("path", [REST_CLIENT, MCP_CLIENT])
def test_aome_distiller_client_module_exists(path: Path) -> None:
    _skip_if_aome_missing()
    assert path.is_file(), f"missing {path}"


@pytest.mark.cross_repo
@pytest.mark.parametrize(
    "subject",
    [
        "aome.distiller.concept.synced",
        "aome.distiller.vocabulary.imported",
        "aome.distiller.qa.indexed",
        "aome.distiller.federation.registered",
        "aome.distiller.mapping.built",
    ],
)
def test_aome_distiller_bus_subject_published(subject: str) -> None:
    _skip_if_aome_missing()
    text = CONSTANTS.read_text(encoding="utf-8")
    assert f'"{subject}"' in text, (
        f"{CONSTANTS}: missing bus subject {subject!r}"
    )


# ---------------------------------------------------------------------------
# Distiller side
# ---------------------------------------------------------------------------
def _collect_router_paths(routes_file: Path) -> tuple[str, set[str]]:
    """Return (router_prefix, set_of_decorated_paths)."""
    source = routes_file.read_text(encoding="utf-8")
    tree = ast.parse(source)
    prefix = ""
    paths: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "router"
                    and isinstance(node.value, ast.Call)
                ):
                    for kw in node.value.keywords:
                        if kw.arg == "prefix" and isinstance(
                            kw.value, ast.Constant
                        ) and isinstance(kw.value.value, str):
                            prefix = kw.value.value
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for deco in node.decorator_list:
                if not isinstance(deco, ast.Call):
                    continue
                if not isinstance(deco.func, ast.Attribute):
                    continue
                if deco.func.attr not in {
                    "get",
                    "post",
                    "put",
                    "delete",
                    "patch",
                }:
                    continue
                if not deco.args:
                    continue
                first = deco.args[0]
                if isinstance(first, ast.Constant) and isinstance(
                    first.value, str
                ):
                    paths.add(first.value)
    return prefix, paths


@pytest.fixture(scope="module")
def distiller_router() -> tuple[str, set[str]]:
    _skip_if_distiller_missing()
    if not DISTILLER_ROUTES.is_file():
        pytest.skip(f"Distiller routes module not present at {DISTILLER_ROUTES}")
    return _collect_router_paths(DISTILLER_ROUTES)


@pytest.mark.cross_repo
def test_distiller_router_prefix_is_api_v1_aome(
    distiller_router: tuple[str, set[str]],
) -> None:
    prefix, _paths = distiller_router
    assert prefix == "/api/v1/aome", (
        f"Distiller router prefix = {prefix!r}, expected '/api/v1/aome'"
    )


@pytest.mark.cross_repo
@pytest.mark.parametrize(
    "relative_path",
    ["/phrases", "/categories", "/mappings", "/stats"],
)
def test_distiller_route_declared(
    relative_path: str,
    distiller_router: tuple[str, set[str]],
) -> None:
    _prefix, paths = distiller_router
    assert relative_path in paths, (
        f"{DISTILLER_ROUTES}: missing {relative_path!r}; found {sorted(paths)}"
    )


# ---------------------------------------------------------------------------
# Live round-trip placeholder — RT-14 S4 activates this
# ---------------------------------------------------------------------------
@pytest.mark.requires_distiller_live
def test_live_loader_round_trip() -> None:
    """Placeholder — activated by RT-14 S4.

    When enabled, this test will:
      1. Boot AOME on :3100 and Distiller on :8002 (docker-compose).
      2. POST an AOME phrase via AOME /api/v1/vocab.
      3. Wait for ``aome.distiller.concept.synced`` bus event.
      4. GET Distiller /api/v1/aome/phrases and assert the phrase is
         visible with the expected id + name.
    """
    pytest.fail(
        "TODO(RT-14 S4): live loader round-trip not yet implemented"
    )
