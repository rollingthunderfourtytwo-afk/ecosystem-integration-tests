"""Back-office ↔ UX-lane event boundary contract tests (RT-15 S7).

The RT-9 locked design decision is:

- AOME back-office lane: ``aome.*``, ``sentinel.*``, ``cto.*`` over
  bus + webhook.
- Sky Parlour + crucible/p1 UX lane: OTLP / HTTP → SQLite collector on
  port 3001. ``aurora.*`` / ``skyparlour.*`` / ``fornax:*`` subjects
  NEVER appear in AOME bus constants.

RT-14 S1 shipped a placeholder that held the line on the back-office
side (``FORBIDDEN_SUBJECT_PREFIXES`` + the ``BUS_*`` constants sweep).
RT-15 S7 replaces the two skipped placeholders with the UX-lane half
of the contract:

* **Test 1** — back-office ``BUS_*`` constants never start with a UX
  prefix (tightened carry-over of the RT-14 S1 sweep).
* **Test 2** — UX ``UxEventType`` enum values are all ``aurora.*``.
* **Test 3** — AST scan of ``src/aome/uxlane/*.py`` asserts no import
  of ``aome.events``, ``aome.observability``, or ``aome.utils.constants``.
* **Test 4** — AST scan of back-office ``src/aome/*.py`` asserts no
  import of ``aome.uxlane`` (except the S6 admin REST proxy).
* **Test 5** — AOME's ``scripts/verify_event_boundary.py --strict``
  exit code is 0.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
AOME_SRC = AOME_ROOT / "src" / "aome"
CONSTANTS = AOME_SRC / "utils" / "constants.py"
UXLANE_DIR = AOME_SRC / "uxlane"
UXLANE_EVENT_TYPES = UXLANE_DIR / "event_types.py"
VERIFY_SCRIPT = AOME_ROOT / "scripts" / "verify_event_boundary.py"

# UX-lane prefixes — forbidden on back-office BUS_* constants, required
# on UX-lane subjects.
UX_PREFIXES: tuple[str, ...] = (
    "aurora.",
    "skyparlour.",
    "sky_parlour.",
    "fornax:",
    "otlp.",
)

# Back-office prefixes — allowed on BUS_*, forbidden on UX.
BACK_OFFICE_PREFIXES: tuple[str, ...] = (
    "aome.",
    "crucible.",
    "sentinel.",
    "cto.",
)

# Back-office modules the UX lane must not import from.
UX_FORBIDDEN_BACK_OFFICE_IMPORTS: tuple[str, ...] = (
    "aome.events",
    "aome.observability",
    "aome.utils.constants",
)

# Back-office modules that MAY import ``aome.uxlane`` — S6 admin REST
# proxy plus the admin app factory. Kept in sync with
# ``configs/event_boundary_allowlist.yaml``.
RULE_D_ALLOWLIST: frozenset[str] = frozenset(
    {
        "src/aome/api/admin/uxlane_routes.py",
        "src/aome/api/admin/app.py",
    }
)

# Regex: pick up `BUS_FOO: str = "some.subject"` lines.
_BUS_LINE = re.compile(
    r'^(BUS_[A-Z0-9_]+)\s*:\s*str\s*=\s*"([^"]+)"\s*$',
    re.MULTILINE,
)

pytestmark = pytest.mark.cross_repo


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _skip_if_missing(path: Path) -> None:
    if not path.is_file() and not path.is_dir():
        pytest.skip(f"AOME path missing at {path}")


def _collect_bus_constants() -> dict[str, str]:
    text = CONSTANTS.read_text(encoding="utf-8")
    return dict(_BUS_LINE.findall(text))


def _walk_py_files(root: Path, exclude: frozenset[str] = frozenset()) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(AOME_ROOT).as_posix()
        if rel in exclude:
            continue
        files.append(path)
    return files


# ---------------------------------------------------------------------------
# Test 1 — back-office BUS_* constants do not start with UX prefixes.
# (Tightened carry-over from RT-14 S1.)
# ---------------------------------------------------------------------------


def test_back_office_bus_constants_do_not_leak_ux_prefix() -> None:
    """Back-office lane discipline: no ``BUS_*`` constant starts with a
    UX-lane prefix."""
    _skip_if_missing(CONSTANTS)
    constants = _collect_bus_constants()
    assert constants, f"{CONSTANTS}: expected at least one BUS_* constant"
    violations: list[tuple[str, str]] = []
    for name, value in constants.items():
        if any(value.startswith(p) for p in UX_PREFIXES):
            violations.append((name, value))
    assert not violations, (
        f"BUS_* constants leaked UX-lane prefixes: {violations}"
    )


# ---------------------------------------------------------------------------
# Test 2 — UX subjects inventory. Every UxEventType value starts with
# ``aurora.``.
# ---------------------------------------------------------------------------


def test_ux_event_types_all_start_with_aurora() -> None:
    """UX-lane subject discipline: every ``UxEventType`` value starts
    with ``aurora.``."""
    _skip_if_missing(UXLANE_EVENT_TYPES)
    text = UXLANE_EVENT_TYPES.read_text(encoding="utf-8")
    # Match enum member assignments `NAME = "value"` inside the enum body.
    pairs = re.findall(r'^\s*([A-Z_]+)\s*=\s*"([^"]+)"\s*$', text, re.MULTILINE)
    assert pairs, f"{UXLANE_EVENT_TYPES}: expected UxEventType members"
    offenders = [(name, value) for name, value in pairs if not value.startswith("aurora.")]
    assert not offenders, (
        f"UxEventType members not in 'aurora.' namespace: {offenders}"
    )


# ---------------------------------------------------------------------------
# Test 3 — UX lane package has no back-office imports.
# ---------------------------------------------------------------------------


def test_uxlane_package_has_no_back_office_imports() -> None:
    """AST scan of ``src/aome/uxlane/*.py`` rejects imports of
    ``aome.events`` / ``aome.observability`` / ``aome.utils.constants``."""
    _skip_if_missing(UXLANE_DIR)
    violations: list[tuple[str, int, str]] = []
    for path in _walk_py_files(UXLANE_DIR):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:  # pragma: no cover — AOME parses fine
            continue
        rel = path.relative_to(AOME_ROOT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if any(
                    module == root or module.startswith(root + ".")
                    for root in UX_FORBIDDEN_BACK_OFFICE_IMPORTS
                ):
                    violations.append((rel, node.lineno, module))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if any(
                        alias.name == root or alias.name.startswith(root + ".")
                        for root in UX_FORBIDDEN_BACK_OFFICE_IMPORTS
                    ):
                        violations.append((rel, node.lineno, alias.name))
    assert not violations, (
        f"uxlane package imports forbidden back-office module(s): {violations}"
    )


# ---------------------------------------------------------------------------
# Test 4 — back-office modules do not import aome.uxlane.
# ---------------------------------------------------------------------------


def test_back_office_modules_do_not_import_uxlane() -> None:
    """AST scan of the back-office tree rejects any import of
    ``aome.uxlane``. The S6 admin REST proxy + admin app factory are
    the only sanctioned exceptions."""
    _skip_if_missing(AOME_SRC)
    violations: list[tuple[str, int, str]] = []
    for path in _walk_py_files(AOME_SRC, exclude=RULE_D_ALLOWLIST):
        rel = path.relative_to(AOME_ROOT).as_posix()
        if "/uxlane/" in f"/{rel}":
            continue  # covered by test 3
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:  # pragma: no cover
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module == "aome.uxlane" or module.startswith("aome.uxlane."):
                    violations.append((rel, node.lineno, module))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "aome.uxlane" or alias.name.startswith(
                        "aome.uxlane."
                    ):
                        violations.append((rel, node.lineno, alias.name))
    assert not violations, (
        f"back-office modules import aome.uxlane (Rule D): {violations}"
    )


# ---------------------------------------------------------------------------
# Test 5 — AOME's verify_event_boundary.py --strict exits 0.
# ---------------------------------------------------------------------------


@pytest.mark.requires_aome_present
def test_verify_event_boundary_strict_passes() -> None:
    """Invoke AOME's ``scripts/verify_event_boundary.py --strict`` and
    assert the exit code is 0.

    Skipped when AOME is not checked out alongside this repo (e.g. a
    standalone CI job)."""
    if not VERIFY_SCRIPT.is_file():
        pytest.skip(f"AOME verify_event_boundary.py missing at {VERIFY_SCRIPT}")
    result = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT), "--strict", "--quiet"],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(AOME_ROOT),
    )
    assert result.returncode == 0, (
        f"verify_event_boundary.py --strict failed:\n"
        f"stdout={result.stdout!r}\nstderr={result.stderr!r}"
    )
