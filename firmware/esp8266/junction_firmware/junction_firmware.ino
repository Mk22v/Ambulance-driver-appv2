#include <ESP8266WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>

#include "secrets.h"

const char* WIFI_SSID = SECRET_WIFI_SSID;
const char* WIFI_PASS = SECRET_WIFI_PASS;
const char* MQTT_HOST = SECRET_MQTT_HOST;
const int   MQTT_PORT   = 8883;
const char* MQTT_USER = SECRET_MQTT_USER;
const char* MQTT_PASS = SECRET_MQTT_PASS;

const char* JUNCTION_ID = "J1";

#define PIN_RED    D1
#define PIN_GREEN  D3
#define PIN_YELLOW D2

const unsigned long WARNING_MS   = 7000;     // T_switch advance-warning window
const unsigned long MAX_HOLD_MS  = 120000;   // safety cap (backend releases at 50 s)
const unsigned long HEARTBEAT_MS = 5000;
const unsigned long RETRY_MS     = 5000;

enum State { RED_NORMAL, WARNING, GREEN_PREEMPT };
State state = RED_NORMAL;
unsigned long stateStart = 0, lastHb = 0, lastRetry = 0, lastFlash = 0;
bool yellowOn = false;

WiFiClientSecure espClient;
PubSubClient mqtt(espClient);
String topicCmd, topicHb, topicStatus;

void setState(State s) {
  state = s;
  stateStart = millis();
  Serial.println(s == RED_NORMAL ? "State -> RED_NORMAL" :
                 s == WARNING ? "State -> WARNING (yellow flashing)" :
                                "State -> GREEN_PREEMPT");
}

void failSafe() { if (state != RED_NORMAL) setState(RED_NORMAL); }

void applyLeds() {
  if (state == RED_NORMAL) {
    digitalWrite(PIN_RED, HIGH); digitalWrite(PIN_GREEN, LOW); digitalWrite(PIN_YELLOW, LOW);
  } else if (state == WARNING) {
    digitalWrite(PIN_RED, HIGH); digitalWrite(PIN_GREEN, LOW);
    if (millis() - lastFlash >= 250) {
      lastFlash = millis();
      yellowOn = !yellowOn;
      digitalWrite(PIN_YELLOW, yellowOn);
    }
  } else {
    digitalWrite(PIN_RED, LOW); digitalWrite(PIN_GREEN, HIGH); digitalWrite(PIN_YELLOW, LOW);
  }
}

void onMessage(char* topic, byte* payload, unsigned int len) {
  char buf[128];
  if (len >= sizeof(buf)) len = sizeof(buf) - 1;
  memcpy(buf, payload, len);
  buf[len] = '\0';
  Serial.print("MQTT in: "); Serial.println(buf);

  if (strstr(buf, "preempt")) {
    if (state == RED_NORMAL) setState(WARNING);   // duplicate commands ignored
  } else if (strstr(buf, "release")) {
    failSafe();
  }
}

void connectWifi() {
  Serial.print("WiFi connecting");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < 15000) {
    delay(300); Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? " WiFi OK" : " WiFi FAILED");
}

bool connectMqtt() {
  String clientId = String("junction-") + JUNCTION_ID;
  Serial.print("MQTT connecting... ");
  // Last Will: broker publishes "offline" if this device drops unexpectedly
  if (mqtt.connect(clientId.c_str(), MQTT_USER, MQTT_PASS,
                   topicStatus.c_str(), 1, true, "offline")) {
    Serial.println("MQTT OK");
    mqtt.subscribe(topicCmd.c_str(), 1);
    mqtt.publish(topicStatus.c_str(), "online", true);
    return true;
  }
  Serial.print("failed, rc="); Serial.println(mqtt.state());
  return false;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_RED, OUTPUT); pinMode(PIN_GREEN, OUTPUT); pinMode(PIN_YELLOW, OUTPUT);
  applyLeds();                                   // starts RED_NORMAL

  topicCmd    = String("junction/") + JUNCTION_ID + "/command";
  topicHb     = String("junction/") + JUNCTION_ID + "/heartbeat";
  topicStatus = String("junction/") + JUNCTION_ID + "/status";

  espClient.setInsecure();                       // TESTING ONLY: skips certificate check
  espClient.setBufferSizes(512, 512);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMessage);
  connectWifi();
}

void loop() {
  // Any connection loss -> safe state (red), then keep retrying in the background
  if (WiFi.status() != WL_CONNECTED) {
    failSafe();
    if (millis() - lastRetry > RETRY_MS) { lastRetry = millis(); connectWifi(); }
  } else if (!mqtt.connected()) {
    failSafe();
    if (millis() - lastRetry > RETRY_MS) { lastRetry = millis(); connectMqtt(); }
  } else {
    mqtt.loop();
  }

  if (state == WARNING && millis() - stateStart >= WARNING_MS) setState(GREEN_PREEMPT);
  if (state == GREEN_PREEMPT && millis() - stateStart >= MAX_HOLD_MS) {
    Serial.println("Max hold reached, reverting");
    failSafe();
  }
  applyLeds();

  if (mqtt.connected() && millis() - lastHb >= HEARTBEAT_MS) {   // heartbeat
    lastHb = millis();
    char msg[100];
    snprintf(msg, sizeof(msg), "{\"junction_id\":\"%s\",\"phase\":\"%s\",\"t_in_phase\":%lu}",
             JUNCTION_ID, state == GREEN_PREEMPT ? "GREEN" : "RED",
             (millis() - stateStart) / 1000);
    mqtt.publish(topicHb.c_str(), msg);
  }
}
