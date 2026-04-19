"""Shared fixtures for cross-repo contract tests.

Discovery strategy: this project sits at ``Ideate/ecosystem-integration-tests/``
as a sibling to every partner repo. ``REPO_ROOT`` is resolved relative to
``__file__`` so the suite is portable as long as the constellation is checked
out under the same ``Ideate/`` parent.

Partners are described by a ``PartnerSpec`` dataclass — one per codename.
Tests parametrize over the tuple of specs available on disk (missing repos
are skipped, not hard-failed).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import pytest
import yaml

IDEATE_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class PartnerSpec:
    """One partner repository under ``Ideate/``."""

    codename: str                # CRUCIBLE, PRISM, etc.
    namespace: str               # "aome", "constel", ...
    repo_dir: Path               # absolute path to repo root (pyproject.toml lives here)
    src_dir: Path                # absolute path containing the top-level package
    package: str                 # top-level import path (e.g. "aome", "app")
    namespaces_yaml: Path        # configs/federation/namespaces.yaml
    federation_module: str       # import path of the federation package (events live under)
    expected_subject: str        # FederationRegisteredEvent.subject()

    def exists(self) -> bool:
        return self.repo_dir.is_dir() and self.namespaces_yaml.is_file()


# ---------------------------------------------------------------------------
# Partner roster. Ordering is informational — not part of the contract.
# ---------------------------------------------------------------------------
PARTNERS: tuple[PartnerSpec, ...] = (
    PartnerSpec(
        codename="CTO",
        namespace="cto",
        repo_dir=IDEATE_ROOT / "attic_om_poc" / "cto",
        src_dir=IDEATE_ROOT / "attic_om_poc" / "cto" / "src",
        package="cto",
        namespaces_yaml=IDEATE_ROOT / "attic_om_poc" / "cto" / "configs" / "federation" / "namespaces.yaml",
        federation_module="cto.federation.events",
        expected_subject="cto.federation.v1.registered",
    ),
    PartnerSpec(
        codename="CRUCIBLE",
        namespace="aome",
        repo_dir=IDEATE_ROOT / "aome_ext",
        src_dir=IDEATE_ROOT / "aome_ext" / "src",
        package="aome",
        namespaces_yaml=IDEATE_ROOT / "aome_ext" / "configs" / "federation" / "namespaces.yaml",
        federation_module="aome.federation.events",
        expected_subject="aome.federation.v1.registered",
    ),
    PartnerSpec(
        codename="PRISM",
        namespace="constel",
        repo_dir=IDEATE_ROOT / "constel_ext",
        src_dir=IDEATE_ROOT / "constel_ext" / "src",
        package="constel",
        namespaces_yaml=IDEATE_ROOT / "constel_ext" / "configs" / "federation" / "namespaces.yaml",
        federation_module="constel.federation.fcc.events",
        expected_subject="constel.federation.v1.registered",
    ),
    PartnerSpec(
        codename="AURORA",
        namespace="skyparlour",
        repo_dir=IDEATE_ROOT / "sky-parlour_poc" / "sky-parlour",
        src_dir=IDEATE_ROOT / "sky-parlour_poc" / "sky-parlour" / "backend",
        package="app",
        namespaces_yaml=IDEATE_ROOT / "sky-parlour_poc" / "sky-parlour" / "configs" / "federation" / "namespaces.yaml",
        federation_module="app.federation.events",
        expected_subject="aurora.federation.v1.registered",
    ),
    PartnerSpec(
        codename="NEXUS",
        namespace="research_center",
        repo_dir=IDEATE_ROOT / "research_center_ext",
        src_dir=IDEATE_ROOT / "research_center_ext" / "src",
        package="research_center",
        namespaces_yaml=IDEATE_ROOT / "research_center_ext" / "configs" / "federation" / "namespaces.yaml",
        federation_module="research_center.federation.events",
        expected_subject="nexus.federation.v1.registered",
    ),
)

# Active partners = those whose repo + namespaces.yaml are present on disk.
ACTIVE_PARTNERS: tuple[PartnerSpec, ...] = tuple(p for p in PARTNERS if p.exists())


@pytest.fixture(scope="session")
def ideate_root() -> Path:
    return IDEATE_ROOT


@pytest.fixture(scope="session")
def partners() -> tuple[PartnerSpec, ...]:
    return ACTIVE_PARTNERS


def _load_namespaces(path: Path) -> list[dict]:
    with open(path) as f:
        data = yaml.safe_load(f)
    items = data.get("namespaces", [])
    assert isinstance(items, list), f"{path}: expected list at 'namespaces'"
    return items


@pytest.fixture(scope="session")
def partner_namespaces() -> dict[str, list[dict]]:
    """Map ``codename -> list of namespace dicts from configs/federation/namespaces.yaml``."""
    return {p.codename: _load_namespaces(p.namespaces_yaml) for p in ACTIVE_PARTNERS}


@pytest.fixture
def partner_src_path(monkeypatch: pytest.MonkeyPatch) -> Iterator[callable]:
    """Prepend a partner's ``src`` dir to sys.path for the duration of one test."""

    def _push(spec: PartnerSpec) -> None:
        s = str(spec.src_dir)
        if s not in sys.path:
            monkeypatch.syspath_prepend(s)

    yield _push


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Auto-skip live-service tests unless the matching env var is set."""
    live_paom = os.environ.get("PAOM_LIVE") == "1"
    fcc_installed = bool(os.environ.get("FCC_ROOT"))
    live_aome = os.environ.get("AOME_LIVE") == "1"
    live_distiller = os.environ.get("DISTILLER_LIVE") == "1"
    skip_paom = pytest.mark.skip(reason="PAOM not live (set PAOM_LIVE=1 to enable)")
    skip_fcc = pytest.mark.skip(reason="FCC not installed (set FCC_ROOT to enable)")
    skip_aome = pytest.mark.skip(reason="AOME not live (set AOME_LIVE=1 to enable)")
    skip_distiller = pytest.mark.skip(
        reason="Distiller not live (set DISTILLER_LIVE=1 to enable)"
    )
    for item in items:
        if "requires_paom_live" in item.keywords and not live_paom:
            item.add_marker(skip_paom)
        if "requires_fcc_installed" in item.keywords and not fcc_installed:
            item.add_marker(skip_fcc)
        if "requires_aome_live" in item.keywords and not live_aome:
            item.add_marker(skip_aome)
        if "requires_distiller_live" in item.keywords and not live_distiller:
            item.add_marker(skip_distiller)
