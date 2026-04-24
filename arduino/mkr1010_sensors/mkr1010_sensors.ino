#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include "secrets.h"   // WiFi credentials and broker IP — not committed to git

#define DHTPIN    4
#define DHTTYPE   DHT22
#define LIGHT_PIN A0

const char NODE_ID[]        = "capteurs";
const char MQTT_CLIENT_ID[] = "esp32-capteurs";
const char MQTT_TOPIC[]     = "nodes/capteurs/sensors";
const char MQTT_CMD_TOPIC[] = "nodes/capteurs/commands";
const int  MQTT_PORT        = 1883;
const unsigned long PUB_INTERVAL = 5000;

DHT dht(DHTPIN, DHTTYPE);
WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

unsigned long lastPublish = 0;
bool ledState = false;

// ---------------------------------------------------------
void connectWifi() {
  Serial.print("Connecting to WiFi...");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(" OK");
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());
}

// ---------------------------------------------------------
void onCommand(char* topic, byte* payload, unsigned int length) {
  String msg;
  for (unsigned int i = 0; i < length; i++) msg += (char)payload[i];

  Serial.print("Command received: ");
  Serial.println(msg);

  JsonDocument doc;
  if (deserializeJson(doc, msg)) return;

  const char* command = doc["command"];
  if (strcmp(command, "led_on") == 0) {
    ledState = true;
    Serial.println("  -> LED ON");
  } else if (strcmp(command, "led_off") == 0) {
    ledState = false;
    Serial.println("  -> LED OFF");
  } else if (strcmp(command, "status") == 0) {
    lastPublish = 0;   // trigger immediate publish
    Serial.println("  -> Status requested, publishing now");
  }
}

// ---------------------------------------------------------
void connectMqtt() {
  mqttClient.setServer(MQTT_BROKER_IP, MQTT_PORT);
  mqttClient.setCallback(onCommand);

  Serial.print("Connecting to MQTT...");
  while (!mqttClient.connect(MQTT_CLIENT_ID)) {
    Serial.print(".");
    delay(1000);
  }
  Serial.println(" OK");
  mqttClient.subscribe(MQTT_CMD_TOPIC);
  Serial.print("Subscribed to: ");
  Serial.println(MQTT_CMD_TOPIC);
}

// ---------------------------------------------------------
void publishSensors() {
  float temperature = dht.readTemperature();
  float humidity    = dht.readHumidity();
  int   luminosity  = analogRead(LIGHT_PIN);

  if (isnan(temperature) || isnan(humidity)) {
    Serial.println("DHT22 read error");
    return;
  }

  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["ip"]      = WiFi.localIP().toString();

  JsonObject sensors = doc["sensors"].to<JsonObject>();
  sensors["temperature"] = temperature;
  sensors["humidity"]    = humidity;
  sensors["luminosity"]  = luminosity;

  doc["timestamp"] = millis();

  char buf[256];
  serializeJson(doc, buf);
  mqttClient.publish(MQTT_TOPIC, buf);

  Serial.print("Published: ");
  Serial.println(buf);
}

// ---------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(1000);
  dht.begin();
  connectWifi();
  connectMqtt();
}

// ---------------------------------------------------------
void loop() {
  if (!mqttClient.connected()) connectMqtt();
  mqttClient.loop();

  if (millis() - lastPublish >= PUB_INTERVAL) {
    publishSensors();
    lastPublish = millis();
  }
}
