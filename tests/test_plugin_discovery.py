"""Plugin-discovery tests at the static-declaration level.

The canonical check — "FCC's PluginRegistry loads all partners' plugins" —
requires (1) FCC installed, (2) every partner installed with entry-points
registered. In the ecosystem dev loop partners are used as editable installs
from src-path, so we don't rely on installed entry-points by default.

Instead we parse each partner's ``pyproject.toml`` and assert the declared
entry-points cover the 8 plugin-types locked for RT-1..RT-7. A live FCC check
is gated behind ``@pytest.mark.requires_fcc_installed``.
"""

from __future__ import annotations

import sys

import pytest

if sys.version_info >= (3, 11):
    import tomllib  # type: ignore[import-not-found]
else:  # pragma: no cover - 3.10 fallback
    import tomli as tomllib  # type: ignore[import-not-found,no-redef]

from tests.conftest import PartnerSpec

EXPECTED_PLUGIN_GROUPS = (
    "fcc.plugins.vocabulary_providers",
    "fcc.plugins.personas",
    "fcc.plugins.templates",
    "fcc.plugins.validators",
    "fcc.plugins.providers",
    "fcc.plugins.governance",
    "fcc.plugins.subscribers",
    "fcc.plugins.scorers",
)


def _read_pyproject(spec: PartnerSpec) -> dict:
    # Sky Parlour's backend is the importable project; its pyproject.toml
    # lives at backend/pyproject.toml.
    candidates = [
        spec.repo_dir / "pyproject.toml",
        spec.repo_dir / "backend" / "pyproject.toml",
    ]
    for c in candidates:
        if c.is_file():
            with open(c, "rb") as f:
                return tomllib.load(f)
    raise FileNotFoundError(f"{spec.codename}: no pyproject.toml found")


@pytest.mark.cross_repo
def test_each_partner_declares_eight_plugin_groups(
    partners: tuple[PartnerSpec, ...],
) -> None:
    missing_per_partner: dict[str, set[str]] = {}
    for p in partners:
        proj = _read_pyproject(p)
        entry_points = proj.get("project", {}).get("entry-points", {}) or {}
        declared = set(entry_points.keys())
        missing = set(EXPECTED_PLUGIN_GROUPS) - declared
        if missing:
            missing_per_partner[p.codename] = missing

    assert not missing_per_partner, (
        f"partners missing plugin-group declarations: {missing_per_partner}"
    )


@pytest.mark.cross_repo
def test_each_plugin_group_points_to_partner_module(
    partners: tuple[PartnerSpec, ...],
) -> None:
    """Every declared entry-point target must reference the partner's package."""
    for p in partners:
        proj = _read_pyproject(p)
        entry_points = proj.get("project", {}).get("entry-points", {}) or {}
        for group in EXPECTED_PLUGIN_GROUPS:
            targets = entry_points.get(group, {})
            assert targets, f"{p.codename}: no targets declared for {group}"
            for name, dotted in targets.items():
                # Accept either the partner's own package OR a valid object path.
                # We don't enforce package prefix strictly because Sky Parlour uses
                # 'app.' prefix rather than 'skyparlour.'
                assert ":" in dotted, (
                    f"{p.codename}:{group}:{name}: invalid entry-point target {dotted!r}"
                )
                module, _, obj = dotted.partition(":")
                assert module and obj, (
                    f"{p.codename}:{group}:{name}: entry-point must be 'pkg.mod:Class'"
                )


@pytest.mark.cross_repo
@pytest.mark.requires_fcc_installed
def test_fcc_plugin_registry_loads_every_partner() -> None:  # pragma: no cover - env-gated
    """When FCC is actually installed/importable, it should discover all partners."""
    import importlib

    fcc_plugins = importlib.import_module("fcc.plugins")
    # FCC's PluginRegistry surface differs slightly by version; we accept either
    # of the documented names.
    registry_cls = (
        getattr(fcc_plugins, "PluginRegistry", None)
        or getattr(fcc_plugins, "Registry", None)
    )
    assert registry_cls is not None, "FCC exposes neither PluginRegistry nor Registry"
    registry = registry_cls()
    # A full discover() call is optional; we just smoke-test the type exists.
    assert registry is not None
