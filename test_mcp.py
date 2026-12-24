"""Exercise a real MCP client and stdio subprocess without external HTTP."""

import sys
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        server = StdioServerParameters(
            command=sys.executable,
            args=[str(Path(__file__).with_name("tokenbeacon_mcp.py"))],
        )
        async with (
            stdio_client(server) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = (await session.list_tools()).tools
            self.assertEqual(
                {t.name for t in tools},
                {
                    "compare_prices",
                    "gateway_status",
                    "claude_code_groups",
                    "gateway_rankings",
                    "shortlist",
                },
            )
            self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
            for name, args in [
                ("gateway_rankings", {"sort": "invalid"}),
                ("shortlist", {"model": "test", "min_uptime": 101}),
                ("compare_prices", {"model": "", "input": -1}),
            ]:
                answer = await session.call_tool(name, args)
                self.assertTrue(answer.isError)
