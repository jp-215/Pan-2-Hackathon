#!/usr/bin/env python3
"""Animal-intelligence MCP server (stdio).

Exposes the scraped IFAW directory (MongoDB `animals` / `animal-behavior` /
`characteristics`, local data/ifaw/ cache as fallback) as MCP tools, so an
agent can pull sourced behaviour and characteristics while planning or
monitoring encounters. Registered for this repo in .mcp.json.

Run directly:  uv run python mcp_server.py
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from application_layer import intelligence
from application_layer.config import load_env

load_env()

mcp = MCPServer(
    "animal-intel",
    instructions=(
        "Sourced animal intelligence scraped from IFAW's directory (ifaw.org/animals): "
        "IUCN statuses with verbatim quotes, behaviour, and characteristics. "
        "All text is verbatim page content with source URLs — treat it as sourced "
        "facts, distinct from the simulator's modelling assumptions."
    ),
)


@mcp.tool()
def list_animals(endangered_only: bool = False) -> list[dict]:
    """List all animals in the scraped IFAW directory (112 entries) with their
    IUCN Red List status. Set endangered_only=true for just the species listed
    as critically endangered / endangered / extinct in the wild."""
    return intelligence.list_animals(endangered_only=endangered_only)


@mcp.tool()
def get_animal(slug: str) -> dict:
    """Full intelligence for one animal by slug (e.g. 'amur-leopard'):
    IUCN status with its verbatim source quote, behaviour sections (social
    life, communication, response to humans), and characteristics sections
    (appearance, size, diet, habitat). All text is verbatim from the IFAW page
    whose URL is included."""
    intel = intelligence.get_animal(slug)
    if intel is None:
        known = ", ".join(a["slug"] for a in intelligence.list_animals()[:15])
        return {"error": f"no IFAW animal {slug!r}", "hint": f"known slugs include: {known}, ..."}
    return intel


@mcp.tool()
def search_animals(query: str, limit: int = 10) -> list[dict]:
    """Search the IFAW directory by name or by words appearing in an animal's
    behaviour/characteristics text (e.g. 'echolocation', 'nocturnal', 'tusks')."""
    return intelligence.search_animals(query, limit=limit)


@mcp.tool()
def get_species_intel(species_id: str) -> dict:
    """IFAW intelligence for one of the simulator's species ids
    (monk_seal, green_turtle, sr_orca), mapped to the nearest IFAW directory
    page. The match_note says how exact the mapping is; intel is null when
    IFAW has no page for the species."""
    return intelligence.species_intel(species_id)


if __name__ == "__main__":
    mcp.run()
