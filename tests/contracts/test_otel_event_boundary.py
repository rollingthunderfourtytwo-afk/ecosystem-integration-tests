"""OTel / back-office ↔ UX-lane event boundary (RT-14 S1 placeholder).

The RT-9 locked design decision is:

- AOME back-office lane: ``aome.*``, ``sentinel.*``, ``cto.*`` over
  bus + webhook.
- Sky Parlour + crucible/p1 UX lane: OTLP / HTTP → SQLite collector on
  port 3001. ``aurora.*`` / ``skyparlour.*`` / ``fornax:*`` subjects
  NEVER appear in AOME bus constants.

AOME already exposes a ``FORBIDDEN_SUBJECT_PREFIXES`` tuple in
``src/aome/utils/constants.py``. This contract test locks that list in
from the ecosystem-integration side.

Most UX-lane cross-checks (collector schema, OTLP attributes,
`fornax:a2a:*` stream shape) are deferred to RT-15 S7 which ships a
dedicated ``uxlane`` module in this repo.
"""

from __future__ import annotations

import re

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
CONSTANTS = AOME_ROOT / "src" / "aome" / "utils" / "constants.py"

pytestmark = pytest.mark.cross_repo

# Any BUS_* constant whose string value begins with one of these
# prefixes is a boundary violation.
FORBIDDEN_PREFIXES: tuple[str, ...] = (
    "aurora.",
    "skyparlour.",
    "sky_parlour.",
    "fornax:",
    "otlp.",
)

# Regex: pick up `BUS_FOO: str = "some.subject"` lines.
_BUS_LINE = re.compile(
    r'^(BUS_[A-Z0-9_]+)\s*:\s*str\s*=\s*"([^"]+)"\s*$',
    re.MULTILINE,
)


def _skip_if_missing() -> None:
    if not CONSTANTS.is_file():
        pytest.skip(f"AOME constants file missing at {CONSTANTS}")


def _collect_bus_constants() -> dict[str, str]:
    text = CONSTANTS.read_text(encoding="utf-8")
    return dict(_BUS_LINE.findall(text))


def test_aome_declares_forbidden_prefix_tuple() -> None:
    """The source file must declare a ``FORBIDDEN_SUBJECT_PREFIXES``
    tuple that a CI script can cross-check."""
    _skip_if_missing()
    text = CONSTANTS.read_text(encoding="utf-8")
    assert "FORBIDDEN_SUBJECT_PREFIXES" in text, (
        f"{CONSTANTS}: expected FORBIDDEN_SUBJECT_PREFIXES tuple"
    )


def test_aome_forbidden_tuple_lists_all_ux_lane_prefixes() -> None:
    """All 5 known UX-lane prefixes must appear in the tuple source."""
    _skip_if_missing()
    text = CONSTANTS.read_text(encoding="utf-8")
    # Match everything between "FORBIDDEN_SUBJECT_PREFIXES" and the next
    # closing ")" assignment.
    start = text.find("FORBIDDEN_SUBJECT_PREFIXES")
    assert start >= 0
    end = text.find(")", start)
    assert end > start, f"{CONSTANTS}: tuple not closed after index {start}"
    body = text[start:end]
    missing = [p for p in FORBIDDEN_PREFIXES if p not in body]
    assert not missing, (
        f"FORBIDDEN_SUBJECT_PREFIXES missing: {missing} "
        f"(declared body = {body!r})"
    )


def test_no_bus_constant_starts_with_forbidden_prefix() -> None:
    """Back-office lane discipline: every ``BUS_*`` constant must stay
    inside AOME's namespace — none may leak into UX-lane subjects."""
    _skip_if_missing()
    constants = _collect_bus_constants()
    assert constants, f"{CONSTANTS}: expected at least one BUS_* constant"
    violations: list[tuple[str, str]] = []
    for name, value in constants.items():
        for prefix in FORBIDDEN_PREFIXES:
            if value.startswith(prefix):
                violations.append((name, value))
                break
    assert not violations, (
        f"Back-office BUS_* leaked UX-lane prefixes: {violations}"
    )


def test_aome_bus_constants_use_known_namespaces() -> None:
    """Back-office subjects must start with one of the approved
    namespace prefixes (``aome.``, ``crucible.``, ``sentinel.``,
    ``cto.``)."""
    _skip_if_missing()
    constants = _collect_bus_constants()
    allowed_prefixes = ("aome.", "crucible.", "sentinel.", "cto.")
    stray: list[tuple[str, str]] = []
    for name, value in constants.items():
        if not value.startswith(allowed_prefixes):
            stray.append((name, value))
    assert not stray, (
        f"BUS_* constants with unexpected namespace: {stray}; "
        f"allowed prefixes = {allowed_prefixes}"
    )


# ---------------------------------------------------------------------------
# RT-15 S7 activates the UX-lane half of this contract.
# ---------------------------------------------------------------------------
@pytest.mark.skip(
    reason="Activated in RT-15 S7 — uxlane module ships there"
)
def test_ux_lane_collector_schema_matches_otlp() -> None:
    """Placeholder. RT-15 S7 will import ``uxlane.collector_schema`` and
    cross-check against OTLP semantic conventions."""
    raise AssertionError("unreachable — placeholder")


@pytest.mark.skip(
    reason="Activated in RT-15 S7 — uxlane module ships there"
)
def test_fornax_stream_shape_matches_a2a_contract() -> None:
    """Placeholder. RT-15 S7 will load the ``fornax:a2a:*`` Redis Streams
    shape and assert it matches the A2A message contract."""
    raise AssertionError("unreachable — placeholder")
