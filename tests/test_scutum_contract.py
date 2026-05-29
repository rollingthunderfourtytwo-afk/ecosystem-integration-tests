"""SCUTUM (Insurance Ontology) federation contract — offline.

Validates that Scutum's v1.0.0 federation surface is present on disk, without
importing the package (Scutum is not installed in this suite's venv). All
checks AST-walk or text-scan source files, matching the offline-first strategy
of the other contract tests.

Covered:
- FCC vocabulary provider class + ``scutum`` namespace + namespaced class map.
- Core model classes (``InsuranceConcept`` / ``InsuranceRelationship``).
- FCC ``vocabulary_providers`` entry-point registration in ``pyproject.toml``.
- The federation event module + ``FederationRegisteredEvent`` (the cross-repo
  event-replay contract enforced generically in ``test_event_replay.py``).
"""

from __future__ import annotations

import ast

import pytest

from tests.conftest import IDEATE_ROOT

SCUTUM_ROOT = IDEATE_ROOT / "scutum_ext"
SRC = SCUTUM_ROOT / "src" / "scutum"
VOCAB_PROVIDER = SRC / "federation" / "fcc" / "vocabulary.py"
EVENTS = SRC / "federation" / "events.py"
MODELS = SRC / "models" / "core.py"
NAMESPACES_YAML = SCUTUM_ROOT / "configs" / "federation" / "namespaces.yaml"
PYPROJECT = SCUTUM_ROOT / "pyproject.toml"

pytestmark = pytest.mark.cross_repo


def _skip_if_missing() -> None:
    if not SRC.is_dir():
        pytest.skip(f"Scutum source not present at {SRC}")


def _class_names(path: str) -> set[str]:
    return {
        node.name
        for node in ast.walk(ast.parse(open(path, encoding="utf-8").read()))
        if isinstance(node, ast.ClassDef)
    }


def test_vocabulary_provider_class_declared() -> None:
    _skip_if_missing()
    assert VOCAB_PROVIDER.is_file(), f"missing {VOCAB_PROVIDER}"
    assert "ScutumVocabularyProvider" in _class_names(str(VOCAB_PROVIDER))


def test_vocabulary_provider_declares_scutum_namespace() -> None:
    _skip_if_missing()
    text = VOCAB_PROVIDER.read_text(encoding="utf-8")
    # get_namespace returns "scutum"; class map keys are namespace-prefixed.
    assert 'return "scutum"' in text
    assert '"scutum:InsuranceConcept"' in text
    assert '"scutum:InsuranceRelationship"' in text


def test_core_model_classes_declared() -> None:
    _skip_if_missing()
    assert MODELS.is_file(), f"missing {MODELS}"
    names = _class_names(str(MODELS))
    for required in ("InsuranceConcept", "InsuranceRelationship"):
        assert required in names, f"{MODELS}: missing {required}"


def test_fcc_entry_point_registered() -> None:
    _skip_if_missing()
    text = PYPROJECT.read_text(encoding="utf-8")
    assert 'fcc.plugins.vocabulary_providers' in text
    assert "scutum.federation.fcc.vocabulary:ScutumVocabularyProvider" in text


def test_federation_event_module_present() -> None:
    _skip_if_missing()
    assert EVENTS.is_file(), f"missing {EVENTS}"
    text = EVENTS.read_text(encoding="utf-8")
    assert "FederationRegisteredEvent" in _class_names(str(EVENTS))
    assert '"scutum.federation.v1.registered"' in text


def test_namespaces_yaml_present_with_concrete_self_entry() -> None:
    _skip_if_missing()
    assert NAMESPACES_YAML.is_file(), f"missing {NAMESPACES_YAML}"
    import yaml

    data = yaml.safe_load(NAMESPACES_YAML.read_text(encoding="utf-8"))
    self_entries = [e for e in data["namespaces"] if e["namespace"] == "scutum"]
    assert len(self_entries) == 1
    self_entry = self_entries[0]
    assert self_entry["prefix"] == "scu"
    assert self_entry["base_uri"]
    assert self_entry["version"] != "awareness"
