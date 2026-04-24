"""
MCP server for IoT/MQTT integration.
Exposes sensor tools over the Model Context Protocol (HTTP/SSE transport).
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from starlette.applications import Starlette
from starlette.routing import Route, Mount
from starlette.responses import JSONResponse
import uvicorn

from mcp.types import Tool, TextContent
from mqtt_handler import MQTTHandler

load_dotenv(Path(__file__).parent.parent / ".env")

MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT   = int(os.getenv("MQTT_PORT", 1883))
SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("SERVER_PORT", 8000))

mqtt_handler = MQTTHandler(MQTT_BROKER, MQTT_PORT)
server = Server("mqtt-iot-server")
sse    = SseServerTransport("/messages")


def log(message: str):
    print(message, file=sys.stderr)


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_sensors",
            description="Get current sensor values (temperature, humidity, luminosity) for a node",
            inputSchema={
                "type": "object",
                "properties": {
                    "node_id": {"type": "string", "description": "Node identifier (optional, returns first known node if omitted)"}
                },
                "required": []
            }
        ),
        Tool(
            name="get_temperature",
            description="Get the current temperature in degrees Celsius",
            inputSchema={
                "type": "object",
                "properties": {
                    "node_id": {"type": "string", "description": "Node identifier (optional)"}
                },
                "required": []
            }
        ),
        Tool(
            name="get_humidity",
            description="Get the current humidity percentage",
            inputSchema={
                "type": "object",
                "properties": {
                    "node_id": {"type": "string", "description": "Node identifier (optional)"}
                },
                "required": []
            }
        ),
        Tool(
            name="get_luminosity",
            description="Get the current raw analog luminosity value",
            inputSchema={
                "type": "object",
                "properties": {
                    "node_id": {"type": "string", "description": "Node identifier (optional)"}
                },
                "required": []
            }
        ),
        Tool(
            name="get_nodes",
            description="List all currently connected nodes and their latest sensor values",
            inputSchema={"type": "object", "properties": {}, "required": []}
        ),
        Tool(
            name="get_history",
            description="Retrieve historical sensor readings from the local database",
            inputSchema={
                "type": "object",
                "properties": {
                    "node_id": {"type": "string", "description": "Filter by node (optional)"},
                    "limit": {"type": "integer", "description": "Number of readings to return (default: 10, max: 100)", "default": 10}
                },
                "required": []
            }
        ),
        Tool(
            name="send_command",
            description="Send a command to a node (led_on, led_off, status)",
            inputSchema={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Command to send",
                        "enum": ["led_on", "led_off", "status"]
                    },
                    "node_id": {"type": "string", "description": "Target node identifier (default: capteurs)", "default": "capteurs"}
                },
                "required": ["command"]
            }
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        node_id = arguments.get("node_id")

        if name == "get_sensors":
            data = mqtt_handler.get_sensors(node_id)
            if not data:
                return [TextContent(type="text", text="No data available. Make sure the sensor node is connected.")]
            result  = f"Node: {data['node_id']} (IP: {data['ip']})\n"
            result += f"Last update: {data['timestamp']}\n\n"
            result += f"Temperature:  {data['temperature']} °C\n"
            result += f"Humidity:     {data['humidity']} %\n"
            result += f"Luminosity:   {data['luminosity']}\n"
            return [TextContent(type="text", text=result)]

        elif name == "get_temperature":
            data = mqtt_handler.get_sensors(node_id)
            if not data or data["temperature"] is None:
                return [TextContent(type="text", text="Temperature data not available.")]
            return [TextContent(type="text", text=f"Temperature: {data['temperature']} °C (node: {data['node_id']}, at: {data['timestamp']})")]

        elif name == "get_humidity":
            data = mqtt_handler.get_sensors(node_id)
            if not data or data["humidity"] is None:
                return [TextContent(type="text", text="Humidity data not available.")]
            return [TextContent(type="text", text=f"Humidity: {data['humidity']} % (node: {data['node_id']}, at: {data['timestamp']})")]

        elif name == "get_luminosity":
            data = mqtt_handler.get_sensors(node_id)
            if not data or data["luminosity"] is None:
                return [TextContent(type="text", text="Luminosity data not available.")]
            return [TextContent(type="text", text=f"Luminosity: {data['luminosity']} (node: {data['node_id']}, at: {data['timestamp']})")]

        elif name == "get_nodes":
            nodes = mqtt_handler.get_all_nodes()
            if not nodes:
                return [TextContent(type="text", text="No nodes connected yet.")]
            lines = [f"{len(nodes)} node(s) connected:\n"]
            for n in nodes:
                lines.append(
                    f"  - {n['node_id']} (IP: {n['ip']}) | "
                    f"T={n['temperature']}°C  H={n['humidity']}%  L={n['luminosity']} | "
                    f"last seen: {n['timestamp']}"
                )
            return [TextContent(type="text", text="\n".join(lines))]

        elif name == "get_history":
            limit = min(int(arguments.get("limit", 10)), 100)
            rows  = mqtt_handler.get_history(node_id, limit)
            if not rows:
                return [TextContent(type="text", text="No historical data available yet.")]
            lines = [f"History ({len(rows)} readings):\n"]
            for r in rows:
                lines.append(
                    f"  [{r['timestamp']}] {r['node_id']} — "
                    f"T={r['temperature']}°C  H={r['humidity']}%  L={r['luminosity']}"
                )
            return [TextContent(type="text", text="\n".join(lines))]

        elif name == "send_command":
            command = arguments.get("command")
            target  = arguments.get("node_id", "capteurs")
            mqtt_handler.send_command(command, target)
            return [TextContent(type="text", text=f"Command '{command}' sent to node '{target}'")]

        else:
            return [TextContent(type="text", text=f"Unknown tool: '{name}'")]

    except Exception as e:
        return [TextContent(type="text", text=f"Error: {str(e)}")]


async def handle_sse(request):
    async with sse.connect_sse(request.scope, request.receive, request._send) as streams:
        await server.run(streams[0], streams[1], server.create_initialization_options())


def health(request):
    nodes = mqtt_handler.get_all_nodes()
    return JSONResponse({
        "status": "ok",
        "mqtt_connected": mqtt_handler.connected,
        "nodes_seen": len(nodes),
        "node_ids": [n["node_id"] for n in nodes]
    })


app = Starlette(
    routes=[
        Route("/sse",      endpoint=handle_sse),
        Mount("/messages", app=sse.handle_post_message),
        Route("/health",   endpoint=health),
    ]
)


if __name__ == "__main__":
    log(f"Starting MCP IoT/MQTT server on {SERVER_HOST}:{SERVER_PORT}")
    log(f"Connecting to MQTT broker: {MQTT_BROKER}:{MQTT_PORT}")

    if mqtt_handler.connect():
        log("MQTT connection established")
    else:
        log("Could not connect to MQTT broker — auto-reconnect is active")

    log(f"MCP server ready — http://{SERVER_HOST}:{SERVER_PORT}")
    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT, log_level="info")
