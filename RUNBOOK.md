# ecosystem-integration-tests — Runbook

Operator-facing runbook for the cross-repo contract suite. Covers
spin-up, execution, failure modes, and how to add a new contract
test.

## TL;DR

```bash
# 1. Offline gate (skips every live-service marker — fast)
make test-offline

# 2. Full live ecosystem (requires partner repos booted locally)
cd ../aome_ext && make ecosystem-up
cd -
AOME_LIVE=1 DISTILLER_LIVE=1 PAOM_LIVE=1 make test-live
cd ../aome_ext && make ecosystem-down
```

## What this repo does

Contract tests that span two or more partner repositories under
`Ideate/`. The suite is **offline-first** — every test uses AST
walking, source-grep, or fixture comparison against the sibling
partner checkouts. No test hits a network service by default.

Live markers (`requires_aome_live`, `requires_paom_live`,
`requires_distiller_live`, `requires_fcc_installed`) gate the handful
of tests that DO hit live services. Those skip cleanly unless the
matching env var is set.

## Preconditions

- The `.venv` under this repo is set up: `python3 -m venv .venv &&
  .venv/bin/pip install -e ".[dev]"`.
- The constellation partner repos are siblings of this one under
  `Ideate/`:

| Partner  | Expected path                                                         |
|----------|-----------------------------------------------------------------------|
| AOME     | `Ideate/aome_ext/`                                                    |
| CTO      | `Ideate/attic_om_poc/cto/`                                            |
| CONSTEL  | `Ideate/constel_ext/`                                                 |
| Aurora   | `Ideate/sky-parlour_poc/sky-parlour/`                                 |
| RC       | `Ideate/research_center_ext/`                                         |
| PAOM     | `Ideate/paom/`                                                        |
| Distiller| `TechnologyArchitecture/Ideate/crucible/distiller_ex/`                |

Missing partner repos are *skipped*, not failed. Only the offline
tests tied to a present partner run.

## Running offline (default)

```bash
make test-offline
# or explicitly:
.venv/bin/pytest -m cross_repo -v
```

Expected: 100+ tests pass, a handful skip (missing partners,
pre-existing issues flagged in RT-14 S1 memory).

## Running against a live ecosystem

AOME ships a full ecosystem orchestrator. From the AOME repo root:

```bash
cd ../aome_ext
make ecosystem-up      # boots aome:3100, paom:9010, distiller:8002
make ecosystem-status  # pretty-prints health for each partner
```

`ecosystem-up` tolerates missing partner repos + uninstalled `.venv`s
— it only fails when a service it tried to boot didn't answer its
`/health/live` probe within 30s.

Then, back in this repo:

```bash
AOME_LIVE=1 DISTILLER_LIVE=1 PAOM_LIVE=1 make test-live
```

Each marker enables one slice of tests:

| Marker                      | Env var            | Gates                                                          |
|-----------------------------|--------------------|----------------------------------------------------------------|
| `requires_aome_live`        | `AOME_LIVE=1`      | Tests that hit `http://localhost:3100`                         |
| `requires_paom_live`        | `PAOM_LIVE=1`      | Tests that hit `http://localhost:9010`                         |
| `requires_distiller_live`   | `DISTILLER_LIVE=1` | Tests that hit `http://localhost:8002`                         |
| `requires_fcc_installed`    | `FCC_ROOT=...`     | Tests that import from the FCC v1.3.5.3 reference source tree  |

When you're done:

```bash
cd ../aome_ext && make ecosystem-down
```

## Failure modes

### `ecosystem-up` warns "paom: not installed"

The PAOM repo was not found at `Ideate/paom/` (or had no `.venv`).
This is a warning, not an error — the suite skips any
`requires_paom_live` tests.

### `ecosystem-up` warns "distiller: not installed"

Same story for Distiller. Expected path is
`TechnologyArchitecture/Ideate/crucible/distiller_ex/backend/`. Set up
the `.venv` there to enable.

### "Port 3100 already in use"

Something is listening on AOME's port. Either `ecosystem-down`
earlier didn't complete cleanly (check `.ecosystem/pids/` under the
AOME repo) or a separate AOME process is running. Kill it manually or
choose a different port.

### `test_live_loader_round_trip` fails even though partners are up

The Distiller round-trip test depends on AOME having populated the
`/api/v1/vocabulary/phrases` endpoint with real data. The loader
tolerates AOME lagging — `distiller_count <= aome_total` — so
failures here usually mean Distiller's cache wasn't invalidated. Dig
into `.ecosystem/logs/distiller.log` + `aome.log`.

### Redis subscriber tests fail with `ImportError: No module named 'redis'`

The Distiller Redis subscriber supports an injectable factory so
tests can skip the real package. The test harness does this for you;
if you see this error, the live test module is imported in an
environment where the subscriber tries to connect for real. Check
the Distiller `.env` for `AOME_VOCAB_REDIS_URL`.

### `test_openapi_aggregate_consumers.py` skips when AOME is up

The test fixture hits `/openapi.aggregate.json` via httpx. If AOME is
booted but the aggregate endpoint returns 404, the RT-14 S7 aggregate
surface didn't register — check the AOME logs for "OpenAPI aggregate
routes registered:" on startup.

## Debugging a single failing test

```bash
.venv/bin/pytest tests/contracts/test_<NAME>.py::test_<CASE> -v -s --tb=long
```

Add `-x` to stop at the first failure. Use `--pdb` to drop into a
debugger on error.

## Adding a new contract test

1. Decide whether your test needs a live service. Offline-first is
   strongly preferred.
2. Put the test under `tests/contracts/` with a name matching
   `test_<PARTNER>_<TOPIC>.py`.
3. Mark every test with `@pytest.mark.cross_repo`. Add
   `@pytest.mark.requires_<partner>_live` only when the test must
   hit a live port.
4. Skip cleanly on missing partner repos via the `ACTIVE_PARTNERS`
   fixture in `tests/conftest.py`.
5. Add a one-line entry to README.md's "RT-14 contract additions"
   section.

## CI integration

A CI job should run:

```bash
make test-offline     # in every PR
make test-live        # nightly, after booting ecosystem
```

Per-partner CI jobs can be narrower — e.g. AOME's CI runs only
`-m "cross_repo and not requires_paom_live and not requires_distiller_live"`
so AOME PRs don't get blocked by partner infra.

## Reference

- Partner roster lives in `tests/conftest.py::PARTNERS`.
- Pytest markers declared in `pyproject.toml`.
- Default `addopts` excludes every live marker so cold runs pass.
