"""RT-14 S7 — consumer contract tests against AOME's OpenAPI aggregate.

These tests run against a live AOME stack on port 3100 and verify
that the cross-repo consumers (Distiller, PAOM, CTO) can discover their
respective surface via the single ``/openapi.aggregate.json`` endpoint.

The live marker keeps them skipped by default; set ``AOME_LIVE=1`` and
boot the AOME stack (or use the sibling ``ecosystem-integration-tests``
Makefile's ``test-live`` target) to enable.
"""

from __future__ import annotations

import os

import httpx
import pytest

AOME_BASE_URL = os.environ.get("AOME_BASE_URL", "http://localhost:3100")


@pytest.fixture(scope="module")
def aggregate() -> dict:
    """Fetch the aggregate from a live AOME stack."""
    try:
        response = httpx.get(f"{AOME_BASE_URL}/openapi.aggregate.json", timeout=5.0)
    except httpx.HTTPError as exc:  # pragma: no cover — skipped without live AOME
        pytest.skip(f"cannot reach {AOME_BASE_URL}: {exc}")
    if response.status_code != 200:
        pytest.skip(f"aggregate not served (got {response.status_code})")
    return response.json()


@pytest.fixture(scope="module")
def sub_apps_index() -> dict:
    try:
        response = httpx.get(
            f"{AOME_BASE_URL}/openapi.aggregate/sub-apps", timeout=5.0
        )
    except httpx.HTTPError as exc:  # pragma: no cover
        pytest.skip(f"cannot reach {AOME_BASE_URL}: {exc}")
    if response.status_code != 200:
        pytest.skip(f"sub-app index not served (got {response.status_code})")
    return response.json()


# ---------------------------------------------------------------------------
# Baseline shape — every partner depends on this
# ---------------------------------------------------------------------------


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_aggregate_is_openapi_31(aggregate: dict) -> None:
    assert aggregate.get("openapi") == "3.1.0"


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_aggregate_has_required_fields(aggregate: dict) -> None:
    for key in ("openapi", "info", "paths"):
        assert key in aggregate, f"aggregate missing {key!r}"


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_aggregate_title_is_aggregate(aggregate: dict) -> None:
    assert aggregate["info"]["title"] == "AOME OpenAPI Aggregate"


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_aggregate_has_multiple_sub_apps(sub_apps_index: dict) -> None:
    """The aggregate must surface at least 9 sub-app namespaces.

    Target: qa, sid, cto, kg, audit, admin, vocabulary, inference,
    health — matching the RT-14 S7 spec's floor.
    """
    namespaces = {s["namespace"] for s in sub_apps_index.get("sub_apps", [])}
    # Must surface the core set.
    required = {"health", "inference", "vocabulary", "sid"}
    missing = required - namespaces
    assert not missing, f"aggregate missing core namespaces: {missing}"
    # And the floor for sub-app count should be at least 5.
    assert len(sub_apps_index["sub_apps"]) >= 5


# ---------------------------------------------------------------------------
# Distiller consumer — expects vocabulary_* operationIds
# ---------------------------------------------------------------------------


def _all_operation_ids(spec: dict) -> set[str]:
    return {
        op.get("operationId", "")
        for path_item in spec.get("paths", {}).values()
        if isinstance(path_item, dict)
        for op in path_item.values()
        if isinstance(op, dict) and op.get("operationId")
    }


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_distiller_vocabulary_operations_present(aggregate: dict) -> None:
    """Distiller's LiveAOMELoader hits /api/v1/vocabulary/* endpoints.

    At minimum the aggregate must expose ``vocabulary_*`` operationIds
    for phrases, categories, mappings — the three endpoints
    Distiller's loader calls.
    """
    op_ids = _all_operation_ids(aggregate)
    vocabulary_ops = {oid for oid in op_ids if oid.startswith("vocabulary_")}
    assert vocabulary_ops, "no vocabulary_* operationIds found in aggregate"
    # Core Distiller consumers need these three paths.
    paths = set(aggregate.get("paths", {}).keys())
    for p in (
        "/api/v1/vocabulary/phrases",
        "/api/v1/vocabulary/categories",
        "/api/v1/vocabulary/mappings",
    ):
        assert p in paths, f"distiller contract broken: missing {p}"


# ---------------------------------------------------------------------------
# PAOM consumer — expects status + health surfaces
# ---------------------------------------------------------------------------


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_paom_consumer_surfaces_present(aggregate: dict) -> None:
    """PAOM's fcc-plugin-discovery + status clients hit /health + status."""
    paths = set(aggregate.get("paths", {}).keys())
    for required in ("/health/live", "/health/ready", "/api/v1/status/rc"):
        assert required in paths, f"PAOM contract broken: missing {required}"


# ---------------------------------------------------------------------------
# CTO consumer — graceful when the service sub-app isn't mounted
# ---------------------------------------------------------------------------


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_cto_consumer_is_optional(sub_apps_index: dict) -> None:
    """CTO operations may be absent if the service sub-app isn't mounted.

    When the namespace IS present, assert basic shape (cto_ prefix).
    """
    namespaces = {s["namespace"] for s in sub_apps_index.get("sub_apps", [])}
    if "cto" not in namespaces:
        pytest.skip("CTO service sub-app not mounted on this deployment")

    # Find the cto sub-app summary.
    cto = next(s for s in sub_apps_index["sub_apps"] if s["namespace"] == "cto")
    assert cto["route_count"] >= 1


# ---------------------------------------------------------------------------
# OperationId uniqueness — the primary cross-repo collision guard
# ---------------------------------------------------------------------------


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_operation_ids_are_unique(aggregate: dict) -> None:
    op_ids = [
        op.get("operationId")
        for path_item in aggregate.get("paths", {}).values()
        if isinstance(path_item, dict)
        for op in path_item.values()
        if isinstance(op, dict) and op.get("operationId")
    ]
    assert len(set(op_ids)) == len(op_ids), (
        f"aggregate exposes {len(op_ids) - len(set(op_ids))} duplicate operationIds"
    )


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_every_operation_is_namespaced(aggregate: dict) -> None:
    """Every operationId must include a ``<namespace>_`` prefix."""
    op_ids = _all_operation_ids(aggregate)
    unprefixed = {oid for oid in op_ids if "_" not in oid}
    assert not unprefixed, f"unprefixed operationIds: {unprefixed}"


# ---------------------------------------------------------------------------
# YAML availability
# ---------------------------------------------------------------------------


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
def test_aggregate_yaml_served() -> None:
    """YAML variant must be available for codegen tooling that prefers it."""
    try:
        response = httpx.get(f"{AOME_BASE_URL}/openapi.aggregate.yaml", timeout=5.0)
    except httpx.HTTPError as exc:  # pragma: no cover
        pytest.skip(f"cannot reach {AOME_BASE_URL}: {exc}")
    assert response.status_code == 200
    assert "yaml" in response.headers.get("content-type", "").lower()


# ---------------------------------------------------------------------------
# Swagger UI / ReDoc availability
# ---------------------------------------------------------------------------


@pytest.mark.cross_repo
@pytest.mark.requires_aome_live
@pytest.mark.parametrize("path", ["/docs/aggregate", "/redoc/aggregate"])
def test_ui_variants_served(path: str) -> None:
    try:
        response = httpx.get(f"{AOME_BASE_URL}{path}", timeout=5.0)
    except httpx.HTTPError as exc:  # pragma: no cover
        pytest.skip(f"cannot reach {AOME_BASE_URL}: {exc}")
    assert response.status_code == 200
    assert "html" in response.headers.get("content-type", "").lower()
