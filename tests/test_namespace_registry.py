"""Namespace-registry cross-consistency tests.

Every partner ships ``configs/federation/namespaces.yaml``. The rules being
enforced here (light, deliberately):

1. Each partner's file parses and has a top-level ``namespaces: [...]`` list.
2. Each entry has the 5 required fields matching FCC v1.3.3 schema.
3. Every partner self-declares its own namespace (authoritative entry).
4. Every partner's *authoritative* entry has a non-empty ``base_uri`` and a
   concrete (non-"awareness") version.
5. Across partners, one namespace resolves to exactly one ``prefix`` and one
   ``base_uri`` (awareness stubs may have empty base_uri, which is fine — a
   partner's canonical base_uri is the ground truth).
6. Prefixes used by the authoritative entry are unique across partners.
"""

from __future__ import annotations

import pytest

from tests.conftest import PartnerSpec

REQUIRED_FIELDS = {"namespace", "prefix", "base_uri", "version", "description"}


@pytest.mark.cross_repo
def test_every_active_partner_has_namespaces_yaml(partners: tuple[PartnerSpec, ...]) -> None:
    assert partners, "no partner repos found on disk — integration suite cannot run"
    for p in partners:
        assert p.namespaces_yaml.exists(), f"{p.codename}: {p.namespaces_yaml} missing"


@pytest.mark.cross_repo
def test_namespace_entries_have_required_fields(
    partner_namespaces: dict[str, list[dict]],
) -> None:
    for codename, entries in partner_namespaces.items():
        assert entries, f"{codename}: empty namespaces list"
        for entry in entries:
            missing = REQUIRED_FIELDS - set(entry)
            assert not missing, f"{codename} entry {entry.get('namespace')!r} missing fields: {missing}"


@pytest.mark.cross_repo
def test_each_partner_declares_itself_authoritatively(
    partners: tuple[PartnerSpec, ...],
    partner_namespaces: dict[str, list[dict]],
) -> None:
    for p in partners:
        entries = partner_namespaces[p.codename]
        self_entries = [e for e in entries if e["namespace"] == p.namespace]
        assert len(self_entries) == 1, (
            f"{p.codename}: expected exactly one self-entry for namespace {p.namespace!r}, "
            f"found {len(self_entries)}"
        )
        self_entry = self_entries[0]
        assert self_entry["base_uri"], f"{p.codename}: empty base_uri on self-entry"
        assert self_entry["version"] != "awareness", (
            f"{p.codename}: self-entry version must be concrete, not 'awareness'"
        )


@pytest.mark.cross_repo
def test_authoritative_prefixes_are_unique_across_partners(
    partners: tuple[PartnerSpec, ...],
    partner_namespaces: dict[str, list[dict]],
) -> None:
    prefix_owner: dict[str, str] = {}
    for p in partners:
        self_entry = next(
            e for e in partner_namespaces[p.codename] if e["namespace"] == p.namespace
        )
        prefix = self_entry["prefix"]
        if prefix in prefix_owner:
            pytest.fail(
                f"prefix collision: {p.codename} claims {prefix!r} already owned by "
                f"{prefix_owner[prefix]}"
            )
        prefix_owner[prefix] = p.codename


@pytest.mark.cross_repo
def test_cross_partner_references_do_not_contradict_authoritative_uris(
    partners: tuple[PartnerSpec, ...],
    partner_namespaces: dict[str, list[dict]],
) -> None:
    # Build authoritative map: namespace -> (prefix, base_uri) taken from each
    # partner's self-entry.
    authoritative: dict[str, tuple[str, str]] = {}
    for p in partners:
        self_entry = next(
            e for e in partner_namespaces[p.codename] if e["namespace"] == p.namespace
        )
        authoritative[p.namespace] = (self_entry["prefix"], self_entry["base_uri"])

    # For every awareness stub referencing a partner, its prefix must match
    # the authoritative prefix; its base_uri must either be empty (awareness)
    # or exactly equal the authoritative base_uri.
    for p in partners:
        for entry in partner_namespaces[p.codename]:
            ns = entry["namespace"]
            if ns == p.namespace or ns not in authoritative:
                continue
            auth_prefix, auth_base = authoritative[ns]
            assert entry["prefix"] == auth_prefix, (
                f"{p.codename} references {ns} with prefix {entry['prefix']!r} — "
                f"authoritative owner declared {auth_prefix!r}"
            )
            if entry["base_uri"]:
                assert entry["base_uri"] == auth_base, (
                    f"{p.codename} references {ns} base_uri {entry['base_uri']!r} — "
                    f"authoritative is {auth_base!r}"
                )


@pytest.mark.cross_repo
def test_constellation_stubs_are_awareness_only(
    partner_namespaces: dict[str, list[dict]],
) -> None:
    """Un-promoted constellation verticals are awareness-only.

    Constellation stubs start as awareness-only ``observer`` entries. Once a
    vertical's owner acks an owner-probe and ships a real release, RC promotes
    it past ``observer`` (to ``producer`` / ``producer_candidate``) and it may
    then carry a concrete owner version. Only entries that are *still* at
    ``observer`` tier are held to the awareness-only rule.
    """
    constellation = {
        "ophiuchus", "serpens", "libra", "crater", "scutum",
        "norma", "pyxis", "vela", "columba", "caelum",
    }
    for codename, entries in partner_namespaces.items():
        for entry in entries:
            if entry["namespace"] not in constellation:
                continue
            if entry.get("fcc_adoption_tier", "observer") != "observer":
                # Promoted vertical — owner may publish a concrete version.
                continue
            assert entry["version"] == "awareness", (
                f"{codename}: un-promoted constellation namespace "
                f"{entry['namespace']!r} (observer tier) must have "
                f"version='awareness'; got {entry['version']!r}"
            )
