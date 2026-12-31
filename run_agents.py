"""Hand a factory reading from a lookup agent to a submission agent."""

import argparse
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT = Path(__file__).resolve().parent
DEMO_SENSORS = ("temp-01", "vib-02", "temp-03")


@asynccontextmanager
async def connect(script):
    parameters = StdioServerParameters(
        command=sys.executable, args=[str(PROJECT / script)], cwd=str(PROJECT)
    )
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


async def call_mcp(session, tool_name, arguments):
    result = await session.call_tool(tool_name, arguments)
    if result.isError:
        detail = " ".join(item.text for item in result.content if item.type == "text")
        raise RuntimeError(detail or f"MCP tool {tool_name} failed.")
    if result.structuredContent is None:
        raise RuntimeError(f"MCP tool {tool_name} returned no structured data.")
    return result.structuredContent


async def choose_tool(client, url, model, tool, role, arguments):
    """Ask the model to call the role's tool, then verify the proposed input."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": role},
            {"role": "user", "content": f"Call the tool once with these exact arguments: {json.dumps(arguments)}"},
        ],
        "tools": [{"type": "function", "function": {
            "name": tool.name, "description": tool.description, "parameters": tool.inputSchema,
        }}],
        "tool_choice": {"type": "function", "function": {"name": tool.name}},
        "temperature": 0,
    }
    try:
        response = await client.post(url, json=payload)
    except httpx.RequestError as exc:
        raise RuntimeError("Could not reach the model endpoint. Start the model server or check LLM_BASE_URL.") from exc
    if not response.is_success:
        raise RuntimeError(f"Model endpoint returned HTTP {response.status_code}. Check LLM_BASE_URL, LLM_MODEL and LLM_API_KEY.")
    try:
        calls = response.json()["choices"][0]["message"]["tool_calls"]
        if len(calls) != 1:
            raise ValueError
        function = calls[0]["function"]
        proposed = json.loads(function["arguments"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RuntimeError(f"The model did not return one valid {tool.name} tool call.") from exc
    if function["name"] != tool.name or proposed != arguments:
        raise RuntimeError(f"The model changed the tool or its arguments for {tool.name}.")
    return proposed


async def run_agent(client, url, model, session, label, role, arguments):
    tool, = (await session.list_tools()).tools
    proposed = await choose_tool(client, url, model, tool, role, arguments)
    print(f"{label} -> {tool.name}", flush=True)
    return await call_mcp(session, tool.name, proposed)


def show_esb_result(result):
    body = result["body"]
    status = result["http_status"]
    if status is None or status >= 400:
        raise RuntimeError(f"ESB {status or 'unavailable'}: {body.get('detail', body)}")
    notification = body["notification"]
    if notification is None:
        outcome = "no notification"
    elif notification.get("delivered"):
        outcome = f"mock {notification['channel']} confirmed for {notification['to']}"
    else:
        outcome = "notification unconfirmed"
    print(f"ESB -> HTTP {status} | {body['status']} | {outcome}", flush=True)


async def run(sensor_ids, check_tools):
    if not check_tools:
        load_dotenv(PROJECT / ".env", encoding="utf-8-sig")
        base_url = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8088/v1").rstrip("/")
        model = os.getenv("LLM_MODEL", "qwen3-0.6b")
        key = os.getenv("LLM_API_KEY", "")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        print(f"Model: {model}", flush=True)
    else:
        headers = {}
        print("MCP tool check (direct calls)", flush=True)

    async with (
        connect("sensor_mcp.py") as sensor,
        connect("alert_mcp.py") as alert,
        httpx.AsyncClient(headers=headers, timeout=90) as client,
    ):
        for sensor_id in sensor_ids:
            print(f"\nSensor: {sensor_id}", flush=True)
            lookup = {"sensor_id": sensor_id}
            if check_tools:
                print("Sensor MCP -> get_reading", flush=True)
                reading = await call_mcp(sensor, "get_reading", lookup)
            else:
                reading = await run_agent(
                    client, f"{base_url}/chat/completions", model, sensor,
                    "Agent 1 (sensor lookup)",
                    "You are the sensor lookup agent. Read only the requested sensor ID.",
                    lookup,
                )
            print(f"Reading: {json.dumps(reading)}", flush=True)
            submission = {"reading": reading}
            if check_tools:
                print("Alert MCP -> submit_reading", flush=True)
                result = await call_mcp(alert, "submit_reading", submission)
            else:
                result = await run_agent(
                    client, f"{base_url}/chat/completions", model, alert,
                    "Agent 2 (ESB submission)",
                    "You are the submission agent. Submit the received reading unchanged.",
                    submission,
                )
            show_esb_result(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sensor_id", nargs="?", help="factory sensor ID, defaults to temp-01")
    parser.add_argument("--demo", action="store_true", help="run all three sensors in order")
    parser.add_argument("--check-tools", action="store_true", help="test MCP directly without an LLM")
    args = parser.parse_args()
    if args.demo and args.sensor_id:
        parser.error("Choose one sensor ID or --demo.")
    sensor_ids = DEMO_SENSORS if args.demo else (args.sensor_id or DEMO_SENSORS[0],)
    try:
        asyncio.run(run(sensor_ids, args.check_tools))
    except* RuntimeError as error_group:
        error = error_group
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
