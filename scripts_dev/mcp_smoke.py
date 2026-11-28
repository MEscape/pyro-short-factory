"""Start the MCP server as a child process and use it like an agent would."""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main(project: str) -> None:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "pyro_studio.mcp_server", "projects"]
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        print("tools:", sorted(t.name for t in tools.tools))
        info = await session.call_tool("inspect_project", {"name": project})
        print("inspect:", info.content[0].text[:160].replace("\n", " "))
        bad = await session.call_tool("inspect_project", {"name": "../media-house"})
        print("traversal refused:", bad.is_error, "|", bad.content[0].text[:80])
        frames = await session.call_tool("snapshot", {"name": project, "times_s": [2.0, 10.0]})
        print(
            "snapshot:",
            [
                (c.type, getattr(c, "mimeType", None), len(getattr(c, "data", "")))
                for c in frames.content
            ],
        )


asyncio.run(main(sys.argv[1]))
