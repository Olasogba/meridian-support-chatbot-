"""Thin async client for the Meridian order-mcp server (Streamable HTTP)."""
from __future__ import annotations

from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from config import MCP_SERVER_URL


async def call_tool(name: str, arguments: dict[str, Any] | None = None) -> str:
    """Open a session, call one tool, return the textual result.

    A fresh connection per call keeps the design stateless and matches the
    pattern used elsewhere in this repo. The MCP server is colocated on GCP
    so handshake latency is acceptable for an interactive chatbot.
    """
    async with streamablehttp_client(MCP_SERVER_URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments or {})
            if result.isError:
                raise RuntimeError(_join_text(result.content))
            return _join_text(result.content)


def _join_text(content: list[Any]) -> str:
    parts: list[str] = []
    for item in content:
        text = getattr(item, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts).strip()
