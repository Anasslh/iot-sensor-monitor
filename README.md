# IoT Sensor Monitor — MCP + MQTT + LLM

A personal project that implements a **Model Context Protocol (MCP)** architecture to let a Large Language Model query IoT sensors in natural language via MQTT.

Ask things like *"What is the current temperature?"* or *"Show me the last 10 sensor readings"* and the LLM automatically calls the right tools to fetch live data from connected nodes.

## Architecture

```
┌─────────────────┐      ┌─────────────────┐
│  Arduino MKR    │      │   MQTT Broker   │
│  (Sensors)      │─────▶│   (Mosquitto /  │
│                 │      │    HiveMQ)      │
└─────────────────┘      └────────┬────────┘
                                  │
                                  ▼
                         ┌─────────────────┐
                         │   MCP Server    │
                         │   (Python)      │
                         │  + SQLite DB    │
                         └────────┬────────┘
                                  │  HTTP/SSE
                                  ▼
                         ┌─────────────────┐
                         │   MCP Client    │
                         │  + Groq LLM     │
                         └─────────────────┘
```

## Project Structure

```
iot-sensor-monitor/
├── arduino/
│   └── mkr1010_sensors/
│       ├── mkr1010_sensors.ino   # Arduino MKR1010 sketch (DHT22 + photoresistor)
│       ├── secrets.h             # WiFi credentials (git-ignored)
│       ├── secrets.h.example     # Template for secrets.h
│       ├── diagram.json          # Wokwi circuit (ESP32 simulation)
│       └── libraries.txt         # Wokwi library list
├── mcp-server/
│   ├── server.py                 # MCP server (HTTP/SSE)
│   ├── mqtt_handler.py           # MQTT connection + SQLite history
│   └── requirements.txt
├── mcp-client/
│   ├── client.py                 # MCP client + Groq LLM integration
│   └── requirements.txt
├── simulator/
│   ├── simulator.py              # Arduino simulator (no hardware needed)
│   └── requirements.txt
├── .env.example                  # Configuration template
├── install.bat                   # Windows setup script
└── README.md
```

## Features

- **Natural language queries** — ask about sensors in plain English via Groq LLM
- **Multi-node support** — wildcard MQTT subscription (`nodes/+/sensors`) handles any number of nodes
- **Sensor history** — SQLite database stores all readings, queryable via MCP
- **Auto-reconnect** — MQTT connection recovers automatically on broker restart
- **Hardware simulator** — test the full pipeline without physical hardware

## MCP Tools

| Tool | Description |
|------|-------------|
| `get_sensors` | All current sensor values for a node |
| `get_temperature` | Current temperature in °C |
| `get_humidity` | Current humidity in % |
| `get_luminosity` | Raw analog luminosity value |
| `get_nodes` | List all currently connected nodes |
| `get_history` | Historical readings from SQLite (filterable by node, limit) |
| `send_command` | Send a command to a node (`led_on`, `led_off`, `status`) |

## MQTT Topics

| Topic | Direction | Payload |
|-------|-----------|---------|
| `nodes/+/sensors` | Node → Broker | JSON with temperature, humidity, luminosity |
| `nodes/<id>/commands` | Broker → Node | JSON with command |

## Prerequisites

- Python 3.10+
- MQTT broker — local [Mosquitto](https://mosquitto.org/download/) or public `broker.hivemq.com`
- Arduino MKR WiFi 1010 with DHT22 sensor and photoresistor (or use the simulator)
- [Groq API key](https://console.groq.com) (free)

## Setup

### 1. Install dependencies

```bash
# Windows
install.bat
```

Or manually:

```bash
python -m venv venv
source venv/bin/activate   # Linux/Mac
# venv\Scripts\activate    # Windows

pip install -r mcp-server/requirements.txt
pip install -r mcp-client/requirements.txt
pip install -r simulator/requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```env
MQTT_BROKER=broker.hivemq.com   # or your local broker IP
MQTT_PORT=1883
SERVER_HOST=0.0.0.0
SERVER_PORT=8000
SERVER_URL=http://localhost:8000/sse
GROQ_API_KEY=gsk_...
```

## Usage

### Without hardware (simulator)

Open 3 terminals:

```bash
# Terminal 1 — Sensor simulator
python simulator/simulator.py

# Terminal 2 — MCP server
python mcp-server/server.py

# Terminal 3 — LLM client
python mcp-client/client.py
```

### With physical Arduino

1. Copy `arduino/mkr1010_sensors/secrets.h.example` to `secrets.h` and fill in your WiFi credentials
2. Flash `mkr1010_sensors.ino` to your Arduino MKR WiFi 1010
3. Start the MCP server and client as above

### Wokwi simulation (browser)

1. Open [wokwi.com](https://wokwi.com) → New Project → ESP32
2. Paste `diagram.json` into the diagram editor
3. Paste `mkr1010_sensors.ino` into `sketch.ino`
4. Add `secrets.h` with:
   ```cpp
   #define WIFI_SSID     "Wokwi-GUEST"
   #define WIFI_PASSWORD ""
   #define MQTT_BROKER_IP "broker.hivemq.com"
   ```
5. Add `libraries.txt` with the library list
6. Hit Play ▶ — the simulated ESP32 will publish real MQTT data to your server

### Example queries

```
What is the current temperature?
Give me all sensor readings
Show me the last 20 measurements
Turn the LED on
What nodes are connected?
```

## Health check

```bash
curl http://localhost:8000/health
# {"status":"ok","mqtt_connected":true,"nodes_seen":1,"node_ids":["capteurs"]}
```

## Tech Stack

- **MCP** — [Model Context Protocol](https://modelcontextprotocol.io) by Anthropic
- **Groq** — LLM inference (llama-3.3-70b-versatile)
- **paho-mqtt** — MQTT client
- **Starlette + uvicorn** — Async HTTP server
- **SQLite** — Sensor history storage
- **Arduino MKR WiFi 1010** — SAMD21 + u-blox NINA WiFi module

## References

- [Model Context Protocol](https://modelcontextprotocol.io)
- [MCP and IoT](https://iotindustriel.com/autres/technologies/intelligence-artificielle/quand-lia-rencontre-liot-comment-le-mcp-simplifie-enfin-lintegration/)
- [Groq API](https://console.groq.com/docs/overview)
- [Wokwi Simulator](https://wokwi.com)
