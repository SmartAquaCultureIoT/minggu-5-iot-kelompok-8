// Lab-3: klien hibrida ESP32 (seq ganjil HTTP POST, seq genap WebSocket)
#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WebSocketsClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
// Wokwi + Private Gateway: host.wokwi.internal. Perangkat fisik: ganti dengan IP laptop.
const char* SERVER_HOST = "host.wokwi.internal";
const uint16_t SERVER_PORT = 8000;
const char* NODE_ID = "esp32-bengkulu-01";

const int PIN_DHT = 4, PIN_WATER = 34, PIN_PUMP = 26, PIN_BUTTON = 15;
const unsigned long SEND_MS = 3000, DEBOUNCE_MS = 40;

DHT dht(PIN_DHT, DHT22);
WebSocketsClient webSocket;
bool pumpOn = false, lastReading = HIGH, stableButton = HIGH;
unsigned long lastSend = 0, lastChange = 0;
uint32_t seqCounter = 0;

void applyPumpState(bool on) {
  pumpOn = on;
  digitalWrite(PIN_PUMP, on ? HIGH : LOW);
  Serial.printf("[POMPA] %s\n", on ? "ON" : "OFF");
}

void onWebSocketEvent(WStype_t type, uint8_t* payload, size_t length) {
  if (type == WStype_CONNECTED) Serial.println("[WS] terhubung");
  else if (type == WStype_DISCONNECTED) Serial.println("[WS] terputus");
  else if (type == WStype_TEXT) {
    JsonDocument doc;
    if (!deserializeJson(doc, payload, length) && strcmp(doc["type"] | "", "ACTUATOR_CMD") == 0) {
      applyPumpState(strcmp(doc["pump_state"] | "OFF", "ON") == 0);
      String ack = String("{\"type\":\"ACK\",\"node_id\":\"") + NODE_ID + "\"}";
      webSocket.sendTXT(ack);
    }
  }
}

String buildTelemetry(float temp, float hum, float waterCm) {
  JsonDocument doc;
  doc["node_id"] = NODE_ID; doc["seq"] = seqCounter;
  doc["temp_c"] = temp; doc["hum_pct"] = hum; doc["water_level_cm"] = waterCm;
  doc["pump_state"] = pumpOn ? "ON" : "OFF";
  String body;
  serializeJson(doc, body);
  return body;
}

void sendTelemetryHttp(const String& body) {
  HTTPClient http;
  http.begin(String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/v1/telemetry");
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(3000);
  int code = http.POST(body);
  Serial.printf("[HTTP POST #%lu] Kode=%d Payload=%u B\n", (unsigned long)seqCounter, code, body.length());
  http.end();
}

void checkButton() {
  bool reading = digitalRead(PIN_BUTTON);
  if (reading != lastReading) { lastChange = millis(); lastReading = reading; }
  if (millis() - lastChange > DEBOUNCE_MS && reading != stableButton) {
    stableButton = reading;
    if (stableButton == LOW) applyPumpState(!pumpOn);  // override manual
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PUMP, OUTPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  dht.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(250); Serial.print("."); }
  Serial.println("\n[WiFi] terhubung");
  webSocket.begin(SERVER_HOST, SERVER_PORT, String("/ws/device/") + NODE_ID);
  webSocket.onEvent(onWebSocketEvent);
  webSocket.setReconnectInterval(3000);
  webSocket.enableHeartbeat(15000, 3000, 2);
}

void loop() {
  webSocket.loop();
  checkButton();
  if (millis() - lastSend >= SEND_MS) {
    lastSend = millis();
    float temp = dht.readTemperature(), hum = dht.readHumidity();
    if (isnan(temp) || isnan(hum)) { Serial.println("[DHT] gagal baca"); return; }
    float water = analogRead(PIN_WATER) * 500.0f / 4095.0f;
    seqCounter++;
    String body = buildTelemetry(temp, hum, water);
    if (seqCounter % 2) sendTelemetryHttp(body);
    else if (webSocket.isConnected()) webSocket.sendTXT(body);
  }
}
