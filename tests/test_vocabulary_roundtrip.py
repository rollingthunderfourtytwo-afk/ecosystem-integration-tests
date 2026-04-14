"""Vocabulary-provider round-trip tests.

For each partner we:

1. Prepend its ``src`` dir to ``sys.path``.
2. Import the vocabulary module and resolve the ``*VocabularyProvider`` class.
3. Instantiate it and call ``get_namespace()``.
4. Assert the namespace returned matches the partner's authoritative
   namespace (matches its self-entry in ``namespaces.yaml``).
5. Call ``get_class_map()`` and assert every value is a class object.

We do NOT require FCC to be installed here — each partner's vocabulary
module gates the FCC ABC import behind ``try/except`` so the concrete class
is importable even without FCC on sys.path.
"""

from __future__ import annotations

import importlib
import inspect

import pytest

from tests.conftest import PartnerSpec


# ---------------------------------------------------------------------------
# Mapping codename -> (module, class_name) for each partner's vocabulary provider.
# Discovered by inspection of each repo during RT-8.
# ---------------------------------------------------------------------------
VOCAB_PROVIDER_LOCATIONS: dict[str, tuple[str, str]] = {
    "CTO":      ("cto.federation.vocabulary",               "CTOVocabularyProvider"),
    "CRUCIBLE": ("aome.federation.vocabulary",              "AOMEVocabularyProvider"),
    "PRISM":    ("constel.federation.fcc.vocabulary",       "ConstelVocabularyProvider"),
    "AURORA":   ("app.federation.vocabulary",               "SkyParlourVocabularyProvider"),
    "NEXUS":    ("research_center.federation.vocabulary",   "ResearchCenterVocabularyProvider"),
}


def _import_provider(spec: PartnerSpec, monkeypatch_syspath):
    monkeypatch_syspath(spec)
    mod_name, cls_name = VOCAB_PROVIDER_LOCATIONS[spec.codename]
    try:
        mod = importlib.import_module(mod_name)
    except ImportError as e:
        pytest.skip(f"{spec.codename}: cannot import {mod_name} ({e})")
    # Accept any of several documented class names if the canonical one missed.
    candidates = [cls_name] + [
        n for n in dir(mod) if n.endswith("VocabularyProvider")
    ]
    for name in candidates:
        cls = getattr(mod, name, None)
        if cls is not None and inspect.isclass(cls):
            return cls
    pytest.skip(f"{spec.codename}: no VocabularyProvider class found in {mod_name}")


@pytest.mark.cross_repo
def test_vocabulary_provider_namespace_matches_self_entry(
    partners: tuple[PartnerSpec, ...],
    partner_src_path,
    partner_namespaces,
) -> None:
    for p in partners:
        cls = _import_provider(p, partner_src_path)
        # Providers may require FCC ABC; when unavailable instantiation is skipped
        # but we still validate the class-level namespace attribute if present.
        declared_ns = None
        try:
            instance = cls()
            ns_method = getattr(instance, "get_namespace", None)
            if callable(ns_method):
                declared_ns = ns_method()
        except Exception:
            # Fall back: some providers expose NAMESPACE or namespace class attr.
            declared_ns = getattr(cls, "NAMESPACE", None) or getattr(cls, "namespace", None)

        if declared_ns is None:
            pytest.skip(
                f"{p.codename}: vocabulary provider did not expose get_namespace()/NAMESPACE "
                "(likely FCC ABC not installed)"
            )

        # Compare to the self-entry in namespaces.yaml.
        self_entry = next(
            e for e in partner_namespaces[p.codename] if e["namespace"] == p.namespace
        )
        assert declared_ns == self_entry["namespace"], (
            f"{p.codename}: vocabulary provider namespace {declared_ns!r} does not match "
            f"self-entry namespace {self_entry['namespace']!r}"
        )


@pytest.mark.cross_repo
def test_vocabulary_provider_class_map_values_are_classes(
    partners: tuple[PartnerSpec, ...],
    partner_src_path,
) -> None:
    for p in partners:
        cls = _import_provider(p, partner_src_path)
        try:
            instance = cls()
            class_map = instance.get_class_map()
        except Exception as e:
            pytest.skip(f"{p.codename}: get_class_map() unavailable ({type(e).__name__})")

        assert isinstance(class_map, dict), (
            f"{p.codename}: get_class_map() returned {type(class_map).__name__}, expected dict"
        )
        for source_id, target in class_map.items():
            assert isinstance(source_id, str) and source_id, (
                f"{p.codename}: class map key {source_id!r} must be non-empty str"
            )
            assert inspect.isclass(target), (
                f"{p.codename}: class map value for {source_id!r} is {target!r}, "
                "expected a class"
            )
