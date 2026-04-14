"""HTTP-contract tests for PAOM -> consumer integrations.

All tests in this module require PAOM live on localhost:9010-9013. They
are skipped by default and enabled via ``PAOM_LIVE=1``.

The URL prefix is ``/v1/`` — not ``/api/v1/``. See CTO MEMORY.md for
history on why /api/v1/embeddings etc. were never real.
"""

from __future__ import annotations

import os

import httpx
import pytest

PAOM_BASE = os.environ.get("PAOM_URL", "http://localhost:9010")


@pytest.mark.cross_repo
@pytest.mark.requires_paom_live
def test_paom_health() -> None:  # pragma: no cover - env-gated
    r = httpx.get(f"{PAOM_BASE}/health", timeout=5.0)
    assert r.status_code == 200


@pytest.mark.cross_repo
@pytest.mark.requires_paom_live
def test_paom_v1_route_accepts_minimal_request() -> None:  # pragma: no cover - env-gated
    r = httpx.post(
        f"{PAOM_BASE}/v1/route",
        json={"prompt": "hello", "archetype": "cto-champion"},
        timeout=5.0,
    )
    assert r.status_code in (200, 202), r.text


@pytest.mark.cross_repo
@pytest.mark.requires_paom_live
def test_paom_v1_infer_accepts_minimal_request() -> None:  # pragma: no cover - env-gated
    r = httpx.post(
        f"{PAOM_BASE}/v1/infer",
        json={"prompt": "echo", "model": "mock"},
        timeout=5.0,
    )
    assert r.status_code in (200, 202), r.text


@pytest.mark.cross_repo
@pytest.mark.requires_paom_live
def test_paom_v1_classify_accepts_minimal_request() -> None:  # pragma: no cover - env-gated
    r = httpx.post(
        f"{PAOM_BASE}/v1/classify",
        json={"text": "classify me", "archetype": "concept-curator"},
        timeout=5.0,
    )
    assert r.status_code in (200, 202, 404), r.text  # 404 acceptable if endpoint deferred


@pytest.mark.cross_repo
@pytest.mark.requires_paom_live
def test_paom_v1_budget_returns_json() -> None:  # pragma: no cover - env-gated
    r = httpx.get(f"{PAOM_BASE}/v1/budget", timeout=5.0)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)
