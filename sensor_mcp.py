"""MCP server for the factory's simulated sensors."""

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError


mcp = FastMCP("Factory Sensor", log_level="WARNING")
READINGS = {
    "temp-01": {"sensor_type": "temperature", "value": 91.5, "unit": "C"},
    "vib-02": {"sensor_type": "vibration", "value": 8.4, "unit": "mm/s"},
    "temp-03": {"sensor_type": "temperature", "value": 80.0, "unit": "C"},
}


@mcp.tool()
def get_reading(sensor_id: str) -> dict[str, str | float]:
    """Look up the simulated reading for the given factory sensor ID."""
    if sensor_id not in READINGS:
        raise ToolError(f"Unknown sensor {sensor_id!r}. Available: {', '.join(READINGS)}.")
    return {"sensor_id": sensor_id, **READINGS[sensor_id]}


if __name__ == "__main__":
    mcp.run(transport="stdio")
