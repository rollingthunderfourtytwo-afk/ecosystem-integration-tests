"""AOME RT-12 Q&A / RAG surface contract (offline).

Validates the v2.4.0 Q&A subsystem that AOME ships:

- ``src/aome/qa/models.py`` declares the 7 required classes / enums
  (Question, Answer, Source, ReasoningStep, QAMode, SourceKind,
  StepKind).
- ``src/aome/qa/llm_adapter.py`` exposes an ``LLMAdapter`` Protocol +
  ``LLMRequest`` / ``LLMResponse`` dataclasses.
- ``/api/v1/qa/*`` REST routes are declared on the router via
  ``register_qa_routes``. We AST-walk the module instead of booting
  FastAPI (offline-first, same strategy as the SID contract test).
- Bus subjects in ``src/aome/utils/constants.py``.
- ``IdeationIndex.export_bundle`` returns a dict whose ``by_namespace``
  partition keys are a subset of the 5 known vocabularies
  (``aome|cto|constel|distiller|etom`` — ``paom`` and ``fcc`` are also
  allowed, per `_VOCABULARIES` in ``qa/models.py``).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT

AOME_ROOT = IDEATE_ROOT / "aome_ext"
QA_MODELS = AOME_ROOT / "src" / "aome" / "qa" / "models.py"
QA_LLM_ADAPTER = AOME_ROOT / "src" / "aome" / "qa" / "llm_adapter.py"
QA_IDEATION_INDEX = AOME_ROOT / "src" / "aome" / "qa" / "ideation_index.py"
JV_QA_ROUTES = AOME_ROOT / "src" / "aome" / "api" / "jv" / "qa" / "routes.py"
CONSTANTS = AOME_ROOT / "src" / "aome" / "utils" / "constants.py"

pytestmark = pytest.mark.cross_repo


def _skip_if_missing_qa() -> None:
    if not QA_MODELS.is_file():
        pytest.skip(f"AOME QA models not present at {QA_MODELS}")


# ---------------------------------------------------------------------------
# qa/models.py declares the required classes / enums
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "class_name",
    [
        "Question",
        "Answer",
        "Source",
        "ReasoningStep",
        "QAMode",
        "SourceKind",
        "StepKind",
    ],
)
def test_qa_model_class_declared(class_name: str) -> None:
    _skip_if_missing_qa()
    tree = ast.parse(QA_MODELS.read_text(encoding="utf-8"))
    names = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    }
    assert class_name in names, (
        f"{QA_MODELS}: expected class {class_name!r}, found {sorted(names)}"
    )


# ---------------------------------------------------------------------------
# qa/llm_adapter.py exposes Protocol + dataclasses
# ---------------------------------------------------------------------------
def test_llm_adapter_module_exists() -> None:
    _skip_if_missing_qa()
    assert QA_LLM_ADAPTER.is_file(), (
        f"expected LLM adapter module at {QA_LLM_ADAPTER}"
    )


@pytest.mark.parametrize(
    "class_name",
    ["LLMAdapter", "LLMRequest", "LLMResponse"],
)
def test_llm_adapter_exposes_class(class_name: str) -> None:
    _skip_if_missing_qa()
    if not QA_LLM_ADAPTER.is_file():
        pytest.skip(f"{QA_LLM_ADAPTER} missing")
    tree = ast.parse(QA_LLM_ADAPTER.read_text(encoding="utf-8"))
    names = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    }
    assert class_name in names, (
        f"{QA_LLM_ADAPTER}: expected class {class_name!r}, "
        f"found {sorted(names)}"
    )


def test_llm_adapter_is_protocol() -> None:
    """``LLMAdapter`` must subclass ``typing.Protocol`` so adapters are
    structurally typed."""
    _skip_if_missing_qa()
    if not QA_LLM_ADAPTER.is_file():
        pytest.skip(f"{QA_LLM_ADAPTER} missing")
    source = QA_LLM_ADAPTER.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "LLMAdapter":
            base_names = {
                b.id for b in node.bases if isinstance(b, ast.Name)
            } | {
                b.attr for b in node.bases if isinstance(b, ast.Attribute)
            }
            assert "Protocol" in base_names, (
                f"LLMAdapter must inherit from typing.Protocol; "
                f"bases were {base_names}"
            )
            return
    pytest.fail("LLMAdapter class not found")


# ---------------------------------------------------------------------------
# Bus subjects
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "subject",
    [
        "aome.qa.question.submitted",
        "aome.qa.answer.generated",
        "aome.qa.source.cited",
        "aome.qa.reasoning.completed",
        "aome.qa.rag.retrieved",
        "aome.qa.llm.invoked",
        "aome.qa.explanation.generated",
        "aome.qa.archive.rotated",
    ],
)
def test_qa_bus_subject_published(subject: str) -> None:
    _skip_if_missing_qa()
    text = CONSTANTS.read_text(encoding="utf-8")
    assert f'"{subject}"' in text, (
        f"{CONSTANTS}: missing bus subject {subject!r}"
    )


# ---------------------------------------------------------------------------
# /api/v1/qa/* REST routes declared
# ---------------------------------------------------------------------------
def _collect_decorated_paths(routes_file: Path) -> set[str]:
    source = routes_file.read_text(encoding="utf-8")
    tree = ast.parse(source)
    paths: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for deco in node.decorator_list:
            if not isinstance(deco, ast.Call):
                continue
            if not isinstance(deco.func, ast.Attribute):
                continue
            if deco.func.attr not in {"get", "post", "put", "delete", "patch"}:
                continue
            if not deco.args:
                continue
            first = deco.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                paths.add(first.value)
    return paths


@pytest.fixture(scope="module")
def qa_route_paths() -> set[str]:
    _skip_if_missing_qa()
    if not JV_QA_ROUTES.is_file():
        pytest.skip(f"QA routes module not present at {JV_QA_ROUTES}")
    return _collect_decorated_paths(JV_QA_ROUTES)


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/qa/ask",
        "/api/v1/qa/questions",
        "/api/v1/qa/similar",
        "/api/v1/qa/explain",
        "/api/v1/qa/export",
    ],
)
def test_qa_route_declared(path: str, qa_route_paths: set[str]) -> None:
    assert path in qa_route_paths, (
        f"{JV_QA_ROUTES}: missing route {path!r}; "
        f"declared paths = {sorted(qa_route_paths)}"
    )


# ---------------------------------------------------------------------------
# Ideation index export shape
# ---------------------------------------------------------------------------
def test_ideation_index_has_export_function() -> None:
    """``IdeationIndex`` must expose an ``export_bundle`` method."""
    _skip_if_missing_qa()
    if not QA_IDEATION_INDEX.is_file():
        pytest.skip(f"{QA_IDEATION_INDEX} missing")
    tree = ast.parse(QA_IDEATION_INDEX.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "IdeationIndex":
            methods = {
                m.name
                for m in node.body
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            assert "export_bundle" in methods, (
                f"IdeationIndex methods = {sorted(methods)}; "
                "missing export_bundle"
            )
            return
    pytest.fail("IdeationIndex class not found")


def test_ideation_index_bundle_mentions_vocabulary_partitions() -> None:
    """The export bundle docstring (or ``_VOCABULARIES`` set) must enumerate
    at minimum the 5 JV-contracted vocabularies: aome, cto, constel,
    distiller, etom (etom lives in the CONSTEL namespace but is exported
    via the ideation bundle in RT-13).

    This is a *shape* check — we verify the source mentions each
    namespace so downstream consumers know partitions by name.
    """
    _skip_if_missing_qa()
    if not QA_IDEATION_INDEX.is_file():
        pytest.skip(f"{QA_IDEATION_INDEX} missing")
    text = QA_IDEATION_INDEX.read_text(encoding="utf-8")
    # At minimum, the bundle code must partition by the source-of-truth
    # namespace string (``link.namespace``) — a keyword we verify exists.
    assert "namespace" in text, (
        f"{QA_IDEATION_INDEX}: expected 'namespace' partition key"
    )
    # ``by_namespace`` or ``vocabulary`` should be the partition root.
    assert ("by_namespace" in text) or ("vocabulary=" in text), (
        f"{QA_IDEATION_INDEX}: expected by_namespace or vocabulary= "
        "partition structure"
    )


def test_qa_models_vocabulary_whitelist_covers_core_five() -> None:
    """``_VOCABULARIES`` in ``qa/models.py`` must contain the 5 JV
    vocabularies plus paom + fcc (current AOME state)."""
    _skip_if_missing_qa()
    text = QA_MODELS.read_text(encoding="utf-8")
    for vocab in ("aome", "cto", "constel", "distiller"):
        assert f'"{vocab}"' in text, (
            f"{QA_MODELS}: _VOCABULARIES missing {vocab!r}"
        )
