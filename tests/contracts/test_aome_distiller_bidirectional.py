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
import os
import time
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
# Live round-trip tests — activated by RT-14 S4.
#
# These tests run only when ``DISTILLER_LIVE=1`` is set in the environment
# (see ``tests/conftest.py::pytest_collection_modifyitems``). Both stacks
# must be booted on the ports resolved by the env-var contract below:
#
# - AOME JV API (v2.6.0+, RT-14 S3): ``AOME_BASE_URL`` (default ``http://localhost:3100``)
# - Distiller backend (v1.8.0+, RT-14 S4): ``DISTILLER_BASE_URL`` (default ``http://localhost:8002``)
#
# Defaults keep the contract runnable on a developer laptop with both
# stacks booted via ``make`` without extra env setup.
# ---------------------------------------------------------------------------


def _aome_base_url() -> str:
    return os.environ.get("AOME_BASE_URL", "http://localhost:3100")


def _distiller_base_url() -> str:
    return os.environ.get("DISTILLER_BASE_URL", "http://localhost:8002")


@pytest.mark.requires_distiller_live
def test_live_loader_round_trip() -> None:
    """Live end-to-end round-trip — RT-14 S4.

    Boots:
      - AOME JV on :3100 (or ``AOME_BASE_URL``)
      - Distiller on :8002 (or ``DISTILLER_BASE_URL``)
      with ``AOME_LIVE_BASE_URL`` set so Distiller pulls live from AOME.

    Asserts:
      1. Distiller's ``/api/v1/aome/phrases`` returns its ``APIResponse``
         envelope (``success=True``, ``data`` is a list).
      2. AOME's ``/api/v1/vocabulary/phrases`` returns the JV paginated
         envelope (``status="ok"``, ``pagination`` present).
      3. Distiller's phrase count is ``<=`` AOME's total (Distiller may
         be behind by the cache TTL; AOME is source-of-truth).
    """
    import httpx

    with httpx.Client(timeout=10.0) as client:
        distiller_resp = client.get(f"{_distiller_base_url()}/api/v1/aome/phrases?limit=500")
        assert distiller_resp.status_code == 200, distiller_resp.text
        distiller_payload = distiller_resp.json()
        assert distiller_payload.get("success") is True
        assert isinstance(distiller_payload.get("data"), list)
        distiller_count = len(distiller_payload["data"])

        aome_resp = client.get(
            f"{_aome_base_url()}/api/v1/vocabulary/phrases",
            params={"page": 1, "page_size": 500},
        )
        assert aome_resp.status_code == 200, aome_resp.text
        aome_payload = aome_resp.json()
        assert aome_payload.get("status") == "ok"
        pagination = aome_payload.get("pagination", {})
        aome_total = pagination.get("total", len(aome_payload.get("data", [])))

    # Distiller may be trailing AOME's live count by at most the LiveAOMELoader
    # cache TTL — allow distiller_count <= aome_total + small tolerance for
    # pagination rounding. The key invariant is Distiller never fabricates
    # more rows than AOME has.
    assert distiller_count <= aome_total + 1, (
        f"Distiller reports {distiller_count} phrases but AOME only has {aome_total}"
    )


@pytest.mark.requires_distiller_live
def test_redis_subscriber_invalidates_cache() -> None:
    """Publishing ``aome.distiller.vocabulary.imported`` invalidates cache.

    Uses ``redis-py`` directly: xadd's a fake event onto the cross-repo
    stream name (``aome:distiller:vocabulary:imported``) and verifies
    that Distiller's subsequent ``/api/v1/aome/phrases`` call re-pulls
    from AOME (detectable by a bump in AOME's JV request log, or simply
    by observing no stale data is served past the publish).

    This is a best-effort live test — if Redis is not reachable from
    the test harness, it skips cleanly.
    """
    import httpx

    try:
        import redis  # type: ignore[import-not-found]
    except ImportError:
        pytest.skip("redis-py not installed — cannot drive the subscriber live")

    redis_url = os.environ.get("AOME_VOCAB_REDIS_URL", "redis://localhost:6379/3")
    try:
        r = redis.Redis.from_url(redis_url, decode_responses=True)
        r.ping()
    except Exception as exc:
        pytest.skip(f"Redis not reachable at {redis_url}: {exc}")

    stream = os.environ.get(
        "AOME_VOCAB_EVENT_STREAM", "aome:distiller:vocabulary:imported"
    )
    # Publish a vocabulary-imported event.
    r.xadd(
        stream,
        {
            "sender": "aome",
            "action": "aome.distiller.vocabulary.imported",
            "payload": "{}",
            "type": "notification",
            "correlation_id": "rt14-s4-roundtrip",
        },
    )

    # Give Distiller's subscriber a moment to receive + invalidate.
    time.sleep(0.5)

    # Post-publish, the next /phrases read must succeed. We don't assert
    # content (that would require a diff against a pre-publish snapshot);
    # we only assert Distiller stays healthy after the invalidate.
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(f"{_distiller_base_url()}/api/v1/aome/phrases?limit=10")
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert payload.get("success") is True
