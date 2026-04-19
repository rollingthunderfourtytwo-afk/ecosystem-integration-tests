# ecosystem-integration-tests

Cross-repo contract tests for the FCC-L2 constellation. Verifies that
five partner repos share compatible federation contracts, namespace
registries, vocabulary class-maps, and event shapes.

## Partners exercised

| Codename | Repo path | Role |
|----------|-----------|------|
| CTO | `../attic_om_poc/cto/` | core (ontology) |
| CRUCIBLE | `../aome_ext/` | core (agentic OM) |
| PRISM | `../constel_ext/` | core (metadata) |
| AURORA | `../sky-parlour_poc/sky-parlour/backend/` | application (visualization) |
| NEXUS | `../research_center_ext/` | foundation (statistical) |
| SENTINEL | `../paom/` | integration (LLM/router) — optional live-mode only |

## Layout

```
ecosystem-integration-tests/
  pyproject.toml           # standalone project, pytest config + markers
  tests/
    conftest.py            # repo path discovery + partner-meta fixtures
    test_namespace_registry.py   # namespaces.yaml cross-consistency
    test_plugin_discovery.py     # FCC entry-point declarations
    test_vocabulary_roundtrip.py # vocabulary provider class-map shape
    test_event_replay.py          # FederationRegisteredEvent round-trip
    test_mcp_contract.py         # PAOM -> CTO / AOME MCP stubs
    test_http_contract.py        # PAOM HTTP endpoints (live marker)
```

## Running

```bash
# default: offline, no live markers
pytest

# include FCC plugin-registry smoke test (needs FCC_ROOT)
FCC_ROOT=/path/to/l2_fcc_agent_team_ext pytest -m requires_fcc_installed

# include PAOM live HTTP/MCP checks (needs PAOM running)
pytest -m requires_paom_live
```

## Markers

- `cross_repo` — default, fast, offline
- `requires_fcc_installed` — skipped unless `FCC_ROOT` env set
- `requires_paom_live` — skipped unless `PAOM_LIVE=1`
- `requires_aome_live` — skipped unless `AOME_LIVE=1` (needs AOME on :3100)
- `requires_distiller_live` — skipped unless `DISTILLER_LIVE=1` (needs Distiller on :8002)

## RT-14 contract additions

RT-14 Sprint 1 added six offline contract modules under
`tests/contracts/` that validate AOME v2.5.0's externally-visible
surfaces from the ecosystem POV:

| Module | Validates |
|--------|-----------|
| `test_aome_sid_contract.py` | RT-13 SID three-layer models + domains + URI prefixes + bus + `/api/v1/sid/*` routes |
| `test_aome_qa_contract.py` | RT-12 Q&A models + `LLMAdapter` Protocol + `/api/v1/qa/*` routes + ideation bundle shape |
| `test_aome_distiller_bidirectional.py` | AOME bridge / handlers / clients + Distiller `/api/v1/aome/*` routes + bus subjects |
| `test_paom_fcc_plugins_aome_consumes.py` | PAOM 8 FCC entry-point groups + AOME PAOM proxy modules |
| `test_otel_event_boundary.py` | Back-office `BUS_*` constants stay out of `aurora.`/`skyparlour.`/`fornax:` UX-lane prefixes |
| `test_a2a_skill_card_complete.py` | JV agent-card parity with `SkillRegistrar` — 10 required skill_ids |

All tests use AST walking + grep-style substring checks against the
partner source trees — no HTTP, no subprocess, no DB. Tests that need
partner repos skip cleanly when those repos are missing. Fixtures for
future AOME-shape offline checks live in
`tests/contracts/fixtures/aome/`.

## Why standalone (not inside any partner)

Co-locating cross-repo tests in any single partner would couple test runs
to that partner's `make check`. By giving integration tests their own
project, each partner can still pass `make check` offline, while the
ecosystem suite validates *inter-repo* contracts separately.

Created as part of **RT-8 (Ecosystem Integration + Release)** in the
FCC-L2 Federation Alignment plan.
