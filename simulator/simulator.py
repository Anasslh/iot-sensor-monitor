"""
Arduino MKR1010 simulator.
Publishes realistic fake sensor data over MQTT every 5 seconds.
Also listens for commands (led_on, led_off, status) and responds to them.

Usage:
    python simulator.py
    python simulator.py --node my_node --broker broker.hivemq.com
"""

import argparse
import json
import math
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt
from dotenv import load_dotenv
import os

load_dotenv(Path(__file__).parent.parent / ".env")

DEFAULT_BROKER   = os.getenv("MQTT_BROKER", "broker.hivemq.com")
DEFAULT_PORT     = int(os.getenv("MQTT_PORT", 1883))
DEFAULT_NODE_ID  = "capteurs"
PUBLISH_INTERVAL = 5

led_state  = False
start_time = time.time()


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


def fake_temperature() -> float:
    elapsed = time.time() - start_time
    base  = 22.0 + 3.0 * math.sin(elapsed / 60)
    noise = random.uniform(-0.3, 0.3)
    return round(base + noise, 1)


def fake_humidity() -> float:
    elapsed = time.time() - start_time
    base  = 55.0 + 10.0 * math.sin(elapsed / 90 + 1)
    noise = random.uniform(-1, 1)
    return round(max(0, min(100, base + noise)), 1)


def fake_luminosity() -> int:
    return random.randint(200, 900)


def build_payload(node_id: str) -> dict:
    return {
        "node_id": node_id,
        "ip": "192.168.1.101",
        "sensors": {
            "temperature": fake_temperature(),
            "humidity":    fake_humidity(),
            "luminosity":  fake_luminosity(),
        },
        "timestamp": int(time.time() * 1000)
    }


class ArduinoSimulator:
    def __init__(self, broker: str, port: int, node_id: str):
        self.broker  = broker
        self.port    = port
        self.node_id = node_id
        self.sensor_topic  = f"nodes/{node_id}/sensors"
        self.command_topic = f"nodes/{node_id}/commands"
        self.connected = False

        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"simulator-{node_id}"
        )
        self.client.on_connect    = self._on_connect
        self.client.on_message    = self._on_message
        self.client.on_disconnect = self._on_disconnect

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            self.connected = True
            client.subscribe(self.command_topic)
            log(f"Connected to {self.broker}:{self.port}")
            log(f"Publishing on : {self.sensor_topic}")
            log(f"Listening for commands on: {self.command_topic}")
        else:
            log(f"MQTT connection failed, code: {reason_code}")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        if reason_code != 0:
            log("Disconnected — attempting to reconnect...")

    def _on_message(self, client, userdata, msg):
        global led_state
        try:
            payload = json.loads(msg.payload.decode())
            command = payload.get("command", "")
            log(f"Command received: {command}")

            if command == "led_on":
                led_state = True
                log("  -> LED ON")
            elif command == "led_off":
                led_state = False
                log("  -> LED OFF")
            elif command == "status":
                log("  -> Immediate publish triggered")
                self._publish()
            else:
                log(f"  -> Unknown command: {command}")
        except Exception as e:
            log(f"Command parse error: {e}")

    def _publish(self):
        payload = build_payload(self.node_id)
        self.client.publish(self.sensor_topic, json.dumps(payload))
        log(
            f"Published — T={payload['sensors']['temperature']}°C  "
            f"H={payload['sensors']['humidity']}%  "
            f"L={payload['sensors']['luminosity']}  "
            f"LED={'ON' if led_state else 'OFF'}"
        )

    def run(self):
        log(f"Starting simulator for node '{self.node_id}'")
        self.client.connect(self.broker, self.port, keepalive=60)
        self.client.loop_start()

        timeout = 10
        while not self.connected and timeout > 0:
            time.sleep(0.5)
            timeout -= 0.5

        if not self.connected:
            log("Could not connect to broker. Check MQTT_BROKER in .env")
            sys.exit(1)

        log(f"Simulator running — publishing every {PUBLISH_INTERVAL}s. Ctrl+C to stop.\n")

        try:
            while True:
                self._publish()
                time.sleep(PUBLISH_INTERVAL)
        except KeyboardInterrupt:
            log("\nSimulator stopped.")
        finally:
            self.client.loop_stop()
            self.client.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Arduino MKR1010 simulator")
    parser.add_argument("--broker", default=DEFAULT_BROKER, help="MQTT broker address")
    parser.add_argument("--port",   default=DEFAULT_PORT, type=int, help="MQTT port")
    parser.add_argument("--node",   default=DEFAULT_NODE_ID, help="Node identifier")
    args = parser.parse_args()

    sim = ArduinoSimulator(args.broker, args.port, args.node)
    sim.run()
