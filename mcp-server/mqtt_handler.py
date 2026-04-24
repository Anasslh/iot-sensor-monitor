"""
MQTT handler for the MCP server.
- Connects to broker with automatic reconnection
- Multi-node support via wildcard topic nodes/+/sensors
- Stores sensor readings in a local SQLite database
"""

import json
import sys
import sqlite3
import threading
from datetime import datetime
from typing import Dict, Any, Optional, List
import paho.mqtt.client as mqtt


DB_PATH = "sensors_history.db"
MAX_HISTORY_ROWS = 10_000


def log(message: str):
    print(message, file=sys.stderr)


def _init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sensor_readings (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            node_id     TEXT    NOT NULL,
            ip          TEXT,
            temperature REAL,
            humidity    REAL,
            luminosity  REAL,
            recorded_at TEXT    NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_node_time ON sensor_readings(node_id, recorded_at)")
    conn.commit()
    conn.close()


class MQTTHandler:
    def __init__(self, broker: str, port: int = 1883):
        self.broker = broker
        self.port = port
        self.connected = False
        self._lock = threading.Lock()
        self._latest: Dict[str, Dict[str, Any]] = {}

        _init_db()

        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect    = self._on_connect
        self.client.on_message    = self._on_message
        self.client.on_disconnect = self._on_disconnect

        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    # ------------------------------------------------------------------
    # MQTT callbacks
    # ------------------------------------------------------------------

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            log(f"Connected to MQTT broker {self.broker}:{self.port}")
            self.connected = True
            client.subscribe("nodes/+/sensors")
        else:
            log(f"MQTT connection failed, code: {reason_code}")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        if reason_code != 0:
            log(f"Disconnected from MQTT broker (code: {reason_code}) — reconnecting...")

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            node_id     = payload.get("node_id", msg.topic.split("/")[1])
            ip          = payload.get("ip", "unknown")
            temperature = payload.get("sensors", {}).get("temperature")
            humidity    = payload.get("sensors", {}).get("humidity")
            luminosity  = payload.get("sensors", {}).get("luminosity")

            entry = {
                "node_id":     node_id,
                "ip":          ip,
                "timestamp":   timestamp,
                "temperature": temperature,
                "humidity":    humidity,
                "luminosity":  luminosity,
            }

            with self._lock:
                self._latest[node_id] = entry

            self._persist(node_id, ip, temperature, humidity, luminosity, timestamp)

        except json.JSONDecodeError as e:
            log(f"JSON parse error: {e}")
        except Exception as e:
            log(f"Message handling error: {e}")

    # ------------------------------------------------------------------
    # SQLite persistence
    # ------------------------------------------------------------------

    def _persist(self, node_id, ip, temperature, humidity, luminosity, recorded_at):
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.execute(
                "INSERT INTO sensor_readings (node_id, ip, temperature, humidity, luminosity, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (node_id, ip, temperature, humidity, luminosity, recorded_at)
            )
            row_count = conn.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0]
            if row_count > MAX_HISTORY_ROWS:
                excess = row_count - MAX_HISTORY_ROWS
                conn.execute(
                    "DELETE FROM sensor_readings WHERE id IN "
                    "(SELECT id FROM sensor_readings ORDER BY id ASC LIMIT ?)",
                    (excess,)
                )
            conn.commit()
            conn.close()
        except Exception as e:
            log(f"SQLite error: {e}")

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def connect(self) -> bool:
        try:
            self.client.connect(self.broker, self.port, keepalive=60)
            self.client.loop_start()
            return True
        except Exception as e:
            log(f"MQTT connection error: {e}")
            return False

    def disconnect(self):
        self.client.loop_stop()
        self.client.disconnect()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_sensors(self, node_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._lock:
            if node_id:
                return self._latest.get(node_id)
            if self._latest:
                return next(iter(self._latest.values()))
            return None

    def get_all_nodes(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._latest.values())

    def get_history(self, node_id: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        try:
            conn = sqlite3.connect(DB_PATH)
            if node_id:
                rows = conn.execute(
                    "SELECT node_id, ip, temperature, humidity, luminosity, recorded_at "
                    "FROM sensor_readings WHERE node_id = ? "
                    "ORDER BY recorded_at DESC LIMIT ?",
                    (node_id, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT node_id, ip, temperature, humidity, luminosity, recorded_at "
                    "FROM sensor_readings ORDER BY recorded_at DESC LIMIT ?",
                    (limit,)
                ).fetchall()
            conn.close()
            return [
                {"node_id": r[0], "ip": r[1], "temperature": r[2],
                 "humidity": r[3], "luminosity": r[4], "timestamp": r[5]}
                for r in rows
            ]
        except Exception as e:
            log(f"History read error: {e}")
            return []

    def send_command(self, command: str, node_id: str = "capteurs"):
        topic = f"nodes/{node_id}/commands"
        message = json.dumps({"command": command})
        self.client.publish(topic, message)
        log(f"Command '{command}' sent to {topic}")
