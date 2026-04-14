"""Event-replay tests — every partner's FederationRegisteredEvent round-trips.

Rule: ``to_bytes()`` -> JSON -> ``from_bytes()`` yields a dataclass that
compares equal on every field. This is the federation bus contract — any
partner can re-emit any other partner's event.
"""

from __future__ import annotations

import importlib
import json

import pytest

from tests.conftest import PartnerSpec


def _import_event_class(spec: PartnerSpec, syspath_pusher):
    syspath_pusher(spec)
    try:
        mod = importlib.import_module(spec.federation_module)
    except ImportError as e:
        pytest.skip(f"{spec.codename}: cannot import {spec.federation_module} ({e})")
    cls = getattr(mod, "FederationRegisteredEvent", None)
    if cls is None:
        pytest.skip(f"{spec.codename}: {spec.federation_module} has no FederationRegisteredEvent")
    return cls


@pytest.mark.cross_repo
def test_event_subject_matches_expected(
    partners: tuple[PartnerSpec, ...],
    partner_src_path,
) -> None:
    for p in partners:
        cls = _import_event_class(p, partner_src_path)
        subject = cls.subject()
        assert subject == p.expected_subject, (
            f"{p.codename}: subject()={subject!r}, expected {p.expected_subject!r}"
        )


@pytest.mark.cross_repo
def test_event_namespace_default_matches_partner(
    partners: tuple[PartnerSpec, ...],
    partner_src_path,
) -> None:
    for p in partners:
        cls = _import_event_class(p, partner_src_path)
        event = cls()
        assert event.namespace == p.namespace, (
            f"{p.codename}: default namespace={event.namespace!r}, expected {p.namespace!r}"
        )


@pytest.mark.cross_repo
def test_event_round_trip_lossless(
    partners: tuple[PartnerSpec, ...],
    partner_src_path,
) -> None:
    """Every partner's event round-trips through bytes losslessly.

    We construct the event using only the common fields guaranteed by the
    contract (version, registered_plugins, namespace_count). Partner-specific
    extensions (e.g. NEXUS ``persona_count``, others' ``class_map_size``)
    round-trip at their dataclass defaults.
    """
    import dataclasses

    for p in partners:
        cls = _import_event_class(p, partner_src_path)
        # Use only fields that are guaranteed present across all partners.
        common_kwargs = dict(
            version="7.0.0",
            registered_plugins=("vocabulary_providers", "personas", "governance"),
            namespace_count=21,
        )
        original = cls(**common_kwargs)
        payload = original.to_bytes()

        # Must be valid JSON bytes.
        parsed = json.loads(payload)
        assert parsed["namespace"] == p.namespace
        assert parsed["version"] == "7.0.0"
        assert parsed["namespace_count"] == 21

        restored = cls.from_bytes(payload)
        # All declared fields must survive the round-trip.
        for fld in dataclasses.fields(cls):
            original_val = getattr(original, fld.name)
            restored_val = getattr(restored, fld.name)
            # tuple/list normalization for registered_plugins
            if isinstance(original_val, tuple):
                assert tuple(restored_val) == original_val, (
                    f"{p.codename}: {fld.name} mismatch {restored_val!r} vs {original_val!r}"
                )
            else:
                assert restored_val == original_val, (
                    f"{p.codename}: {fld.name} mismatch {restored_val!r} vs {original_val!r}"
                )


@pytest.mark.cross_repo
def test_cross_partner_event_registry_has_unique_subjects(
    partners: tuple[PartnerSpec, ...],
    partner_src_path,
) -> None:
    """If we imagine all partners publishing onto one bus, subjects must not collide."""
    subjects: dict[str, str] = {}
    for p in partners:
        cls = _import_event_class(p, partner_src_path)
        subj = cls.subject()
        if subj in subjects:
            pytest.fail(
                f"subject collision: {p.codename} publishes {subj!r}, already owned by "
                f"{subjects[subj]}"
            )
        subjects[subj] = p.codename
