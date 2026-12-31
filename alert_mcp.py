"""MCP server that forwards a reading to the mini ESB over HTTP."""

from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP


mcp = FastMCP("Factory Alert", log_level="WARNING")
ESB_URL = "http://127.0.0.1:8000/readings"


@mcp.tool()
async def submit_reading(reading: dict[str, Any]) -> dict[str, Any]:
    """Forward a reading with sensor_id, sensor_type, value and unit to the ESB."""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(ESB_URL, json=reading)
    except httpx.RequestError:
        return {"http_status": None, "body": {"detail": "Mini ESB is unavailable."}}

    return {"http_status": response.status_code, "body": response.json()}


if __name__ == "__main__":
    mcp.run(transport="stdio")
