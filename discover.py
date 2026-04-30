"""Probe the Meridian MCP server: list tools, resources, prompts."""
import asyncio
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = os.getenv("MCP_SERVER_URL", "https://order-mcp-74afyau24q-uc.a.run.app/mcp")


async def main() -> None:
    print(f"Connecting to {URL}\n")
    async with streamablehttp_client(URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"Server: {init.serverInfo.name} v{init.serverInfo.version}\n")

            tools = (await session.list_tools()).tools
            print(f"== Tools ({len(tools)}) ==")
            for t in tools:
                print(f"\n• {t.name}")
                if t.description:
                    print(f"  desc: {t.description.strip()}")
                schema = t.inputSchema or {}
                props = schema.get("properties", {}) or {}
                required = set(schema.get("required", []) or [])
                if props:
                    print("  args:")
                    for k, v in props.items():
                        flag = "*" if k in required else " "
                        print(f"    {flag} {k}: {json.dumps(v)}")

            try:
                resources = (await session.list_resources()).resources
                print(f"\n== Resources ({len(resources)}) ==")
                for r in resources:
                    print(f"  • {r.uri}  — {r.name}")
            except Exception as e:
                print(f"\n(no resources: {e})")

            try:
                prompts = (await session.list_prompts()).prompts
                print(f"\n== Prompts ({len(prompts)}) ==")
                for p in prompts:
                    print(f"  • {p.name}  — {p.description or ''}")
            except Exception as e:
                print(f"\n(no prompts: {e})")


if __name__ == "__main__":
    asyncio.run(main())
