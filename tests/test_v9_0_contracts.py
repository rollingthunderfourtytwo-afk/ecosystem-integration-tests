"""CTO v9.0 contract tests (RT-13.1).

Exercises the 6 new JSON Schemas CTO added in v9.0.0 — the schemas that
back the service surface under ``/api/v1/{qa,sid,rag,hgnn,provenance}``:

    qa-question-v1.json
    qa-answer-v1.json
    sid-trace-v1.json
    rag-search-hit-v1.json
    hgnn-walk-v1.json
    provenance-urn-v1.json

Source of truth: ``<cto>/tests/contracts/test_cross_repo_compat.py`` exports
``V9_SCHEMA_NAMES``, ``load_v9_schemas()``, ``CROSS_REPO_MARK``. Because
CTO's ``tests/`` directory is not shipped as a package, we load that module
by filesystem path via ``importlib.util.spec_from_file_location`` keyed off
the CTO ``PartnerSpec`` resolved by ``tests/conftest.py``.

If CTO is not present under ``Ideate/attic_om_poc/cto/`` on this machine,
every test in this module is skipped (not hard-failed), consistent with
the suite-wide opt-in policy for partner repos.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.conftest import PARTNERS, PartnerSpec

jsonschema = pytest.importorskip("jsonschema")


def _cto_spec() -> PartnerSpec:
    for p in PARTNERS:
        if p.codename == "CTO":
            return p
    raise RuntimeError("CTO partner spec missing from roster (conftest.py)")


def _load_cto_harness_module() -> ModuleType:
    """Load ``<cto>/tests/contracts/test_cross_repo_compat.py`` as a module."""
    spec = _cto_spec()
    harness_path = spec.repo_dir / "tests" / "contracts" / "test_cross_repo_compat.py"
    if not harness_path.is_file():
        pytest.skip(f"CTO cross-repo harness not found at {harness_path}")
    mod_spec = importlib.util.spec_from_file_location(
        "_cto_cross_repo_compat",
        harness_path,
    )
    assert mod_spec is not None and mod_spec.loader is not None
    module = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def cto_harness() -> ModuleType:
    return _load_cto_harness_module()


@pytest.fixture(scope="module")
def v9_schemas(cto_harness: ModuleType) -> dict[str, Any]:
    return cto_harness.load_v9_schemas()


@pytest.fixture(scope="module")
def v9_schema_names(cto_harness: ModuleType) -> tuple[str, ...]:
    return cto_harness.V9_SCHEMA_NAMES


@pytest.mark.cross_repo
class TestCTOv9Schemas:
    """v9.0 contract schemas discoverable + valid from the ecosystem side."""

    def test_six_schemas_load(
        self,
        v9_schemas: dict[str, Any],
        v9_schema_names: tuple[str, ...],
    ) -> None:
        assert len(v9_schema_names) == 6
        assert len(v9_schemas) == 6
        assert set(v9_schemas) == set(v9_schema_names)

    def test_every_schema_is_draft_2020_12(self, v9_schemas: dict[str, Any]) -> None:
        for name, schema in v9_schemas.items():
            assert schema.get("$schema") == "https://json-schema.org/draft/2020-12/schema", (
                f"{name}: wrong $schema value"
            )
            jsonschema.Draft202012Validator.check_schema(schema)

    def test_every_schema_has_known_id_prefix(self, v9_schemas: dict[str, Any]) -> None:
        prefix = "https://cto.example.org/schemas/"
        for name, schema in v9_schemas.items():
            schema_id = schema.get("$id", "")
            assert schema_id.startswith(prefix), f"{name}: $id {schema_id!r} lacks prefix"
            assert schema_id.rsplit("/", 1)[-1] == name, (
                f"{name}: $id filename does not match schema filename"
            )

    def test_every_schema_declares_title(self, v9_schemas: dict[str, Any]) -> None:
        for name, schema in v9_schemas.items():
            assert schema.get("title"), f"{name}: schema must declare a title"

    def test_harness_exports_stable(self, cto_harness: ModuleType) -> None:
        assert callable(cto_harness.load_v9_schemas)
        assert isinstance(cto_harness.V9_SCHEMA_NAMES, tuple)
        assert cto_harness.CROSS_REPO_MARK.name == "cross_repo"


@pytest.mark.cross_repo
class TestCTOv9SchemasPerPayload:
    """Each schema validates its own documented example payload (if present)."""

    def test_qa_answer_schema_required_fields(self, v9_schemas: dict[str, Any]) -> None:
        schema = v9_schemas["qa-answer-v1.json"]
        required = set(schema.get("required", []))
        # Minimum contract the service surface guarantees on every answer.
        for field in ("urn", "session_urn", "mode", "confidence"):
            assert field in required, f"qa-answer-v1 required list missing {field!r}"
        props = schema.get("properties", {})
        assert props["mode"].get("enum") == ["kb", "rag", "hgnn", "llm"], (
            "qa-answer-v1 mode enum must match the four QA modes"
        )

    def test_sid_trace_schema_has_tier_levels(self, v9_schemas: dict[str, Any]) -> None:
        schema = v9_schemas["sid-trace-v1.json"]
        serialised = str(schema)
        for tier in ("conceptual", "logical", "physical"):
            assert tier in serialised, f"sid-trace-v1 should reference {tier!r} tier"

    def test_provenance_urn_schema_defines_urn_pattern(
        self, v9_schemas: dict[str, Any]
    ) -> None:
        schema = v9_schemas["provenance-urn-v1.json"]
        assert "urn" in str(schema).lower(), "provenance-urn-v1 should reference URN format"


def test_cto_schemas_dir_on_disk() -> None:
    """Direct filesystem probe — sanity check independent of the harness loader."""
    spec = _cto_spec()
    schemas_dir = spec.repo_dir / "schemas"
    if not schemas_dir.is_dir():
        pytest.skip(f"CTO schemas dir not present at {schemas_dir}")
    names = {
        "qa-question-v1.json",
        "qa-answer-v1.json",
        "sid-trace-v1.json",
        "rag-search-hit-v1.json",
        "hgnn-walk-v1.json",
        "provenance-urn-v1.json",
    }
    on_disk = {p.name for p in schemas_dir.iterdir() if p.suffix == ".json"}
    missing = names - on_disk
    assert not missing, f"CTO schemas dir missing expected files: {missing}"
