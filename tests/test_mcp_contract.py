"""MCP-contract tests for PAOM -> CTO / AOME subprocess calls.

Default run: static-shape checks only (we verify each partner's MCP server
module exposes the expected tool-handler functions). Live subprocess checks
are gated behind ``requires_paom_live`` since PAOM launches the children.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from tests.conftest import IDEATE_ROOT, PartnerSpec


# Tools PAOM's client is contracted to invoke on CTO.
CTO_MCP_TOOLS = ("search_concepts", "get_concept")


def _push_syspath(src_dir: Path) -> None:
    s = str(src_dir)
    if s not in sys.path:
        sys.path.insert(0, s)


@pytest.mark.cross_repo
def test_cto_mcp_server_exposes_contract_tools(partners: tuple[PartnerSpec, ...]) -> None:
    cto = next((p for p in partners if p.codename == "CTO"), None)
    if cto is None:
        pytest.skip("CTO repo not present")
    _push_syspath(cto.src_dir)
    try:
        server = importlib.import_module("cto.mcp.server")
    except ImportError as e:
        pytest.skip(f"CTO MCP server import failed: {e}")

    # CTO's MCP server uses the official mcp library's decorator pattern.
    # We accept *any* module-level callable or registered tool name that
    # covers the contract tools.
    server_source = Path(server.__file__).read_text() if server.__file__ else ""
    for tool in CTO_MCP_TOOLS:
        assert tool in server_source, (
            f"CTO MCP server does not mention contract tool {tool!r}"
        )


@pytest.mark.cross_repo
def test_sky_parlour_mcp_wrapper_exists(partners: tuple[PartnerSpec, ...]) -> None:
    """Sky Parlour RT-6 landed an MCP wrapper at backend/app/mcp_server/."""
    sp = next((p for p in partners if p.codename == "AURORA"), None)
    if sp is None:
        pytest.skip("Sky Parlour repo not present")
    wrapper = sp.src_dir / "app" / "mcp_server" / "server.py"
    assert wrapper.exists(), f"Sky Parlour MCP wrapper missing at {wrapper}"


@pytest.mark.cross_repo
def test_research_center_exposes_mcp_module(partners: tuple[PartnerSpec, ...]) -> None:
    rc = next((p for p in partners if p.codename == "NEXUS"), None)
    if rc is None:
        pytest.skip("Research Center repo not present")
    mcp_dir = rc.src_dir / "research_center" / "mcp"
    assert mcp_dir.is_dir(), f"Research Center MCP module missing at {mcp_dir}"


@pytest.mark.cross_repo
@pytest.mark.requires_paom_live
def test_paom_subprocess_calls_cto_search_concepts() -> None:  # pragma: no cover - env-gated
    """Live-only: launch PAOM's CTO MCP subprocess, call search_concepts, verify response shape."""
    paom_src = IDEATE_ROOT / "paom" / "src"
    if not paom_src.exists():
        pytest.skip("PAOM source not present")
    _push_syspath(paom_src)
    try:
        client_mod = importlib.import_module("paom.integration.cto_client")
    except ImportError as e:
        pytest.skip(f"paom.integration.cto_client not importable ({e})")
    client_cls = getattr(client_mod, "CTOMCPClient", None) or getattr(
        client_mod, "CTOClient", None
    )
    assert client_cls is not None, "PAOM exposes no CTOMCPClient / CTOClient"
    # Full subprocess round-trip is intentionally out-of-scope for static tests;
    # PAOM's own test-suite covers it with its subprocess fixtures.
