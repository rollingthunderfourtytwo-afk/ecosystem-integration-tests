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

## Why standalone (not inside any partner)

Co-locating cross-repo tests in any single partner would couple test runs
to that partner's `make check`. By giving integration tests their own
project, each partner can still pass `make check` offline, while the
ecosystem suite validates *inter-repo* contracts separately.

Created as part of **RT-8 (Ecosystem Integration + Release)** in the
FCC-L2 Federation Alignment plan.
