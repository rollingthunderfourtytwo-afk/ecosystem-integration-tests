"""A2A agent card ↔ ``SkillRegistrar`` parity (offline).

AOME's JV app exposes ``/.well-known/agent-card.json`` populated by the
Research Center ``SkillRegistrar``. Each registered skill must be
declared via a ``registrar.register(skill_id="...")`` call inside
``src/aome/api/jv/service.py``. This test AST-walks the service
module, collects every ``skill_id=`` keyword used in a ``register(...)``
call, and asserts the 10 JV Phase-3 required skills are all present.

RT-14 S3 will raise the floor to >= 13 once the new admin / audit /
SID skills land in the JV agent card.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
JV_SERVICE = AOME_ROOT / "src" / "aome" / "api" / "jv" / "service.py"

REQUIRED_SKILLS: tuple[str, ...] = (
    "vocab-search",
    "classify",
    "inference",
    "cross-vocab-augment",
    "get-phrase-detail",
    "get-category-tree",
    "get-vocab-stats",
    "export-vocab",
    "search-phrases",
    "batch-classify",
)

pytestmark = pytest.mark.cross_repo


def _skip_if_missing() -> None:
    if not JV_SERVICE.is_file():
        pytest.skip(f"AOME JV service not present at {JV_SERVICE}")


def _collect_skill_ids(path: Path) -> set[str]:
    """Walk the AST for any call containing a ``skill_id="..."`` keyword."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if (
                kw.arg == "skill_id"
                and isinstance(kw.value, ast.Constant)
                and isinstance(kw.value.value, str)
            ):
                found.add(kw.value.value)
    return found


@pytest.fixture(scope="module")
def skill_ids() -> set[str]:
    _skip_if_missing()
    return _collect_skill_ids(JV_SERVICE)


@pytest.mark.parametrize("skill_id", REQUIRED_SKILLS)
def test_required_skill_registered(
    skill_id: str, skill_ids: set[str]
) -> None:
    assert skill_id in skill_ids, (
        f"{JV_SERVICE}: missing skill_id={skill_id!r}; "
        f"found {sorted(skill_ids)}"
    )


def test_skill_count_at_least_ten(skill_ids: set[str]) -> None:
    """Current AOME JV contract lists >= 10 skills. RT-14 S3 will raise
    this to >= 13."""
    assert len(skill_ids) >= 10, (
        f"{JV_SERVICE}: expected >= 10 skill_ids, "
        f"found {len(skill_ids)}: {sorted(skill_ids)}"
    )


def test_no_unknown_skill_kebab_case_violations(
    skill_ids: set[str],
) -> None:
    """All skill ids must be lower-case kebab strings (A2A / AgentCard
    convention) — no underscores, no mixed case, no slashes."""
    bad: list[str] = []
    for sid in skill_ids:
        if sid != sid.lower():
            bad.append(sid)
            continue
        if "_" in sid or "/" in sid or " " in sid:
            bad.append(sid)
            continue
    assert not bad, f"skill_id values violate kebab-case contract: {bad}"


def test_service_imports_skill_registrar() -> None:
    """The service module must reference ``SkillRegistrar`` so the agent
    card is always built from the same authoritative surface."""
    _skip_if_missing()
    text = JV_SERVICE.read_text(encoding="utf-8")
    assert "SkillRegistrar" in text, (
        f"{JV_SERVICE}: expected SkillRegistrar import / reference"
    )


def test_service_declares_fallback_path() -> None:
    """When the optional ``research-center`` dep is unavailable, the
    service must still build an agent card (fallback path)."""
    _skip_if_missing()
    text = JV_SERVICE.read_text(encoding="utf-8")
    assert "_build_agent_card_fallback" in text or "fallback" in text.lower(), (
        f"{JV_SERVICE}: expected agent-card fallback path"
    )
