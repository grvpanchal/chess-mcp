"""AWS Lambda entry point for chess-mcp.

Deployed behind AWS Lambda Web Adapter: the adapter layer proxies Function
URL invocations to a localhost HTTP server. This module starts FastMCP with
the streamable-HTTP transport on the port LWA expects (``$PORT``, default
8080), and from there normal MCP client traffic flows over HTTPS.
"""

from __future__ import annotations

import os

from chess_mcp.main import setup_environment
from chess_mcp.server import mcp


def main() -> None:
    if not setup_environment():
        raise RuntimeError("Environment setup failed")
    port = int(os.environ.get("PORT", "8080"))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
