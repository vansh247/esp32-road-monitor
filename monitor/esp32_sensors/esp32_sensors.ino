#include <WiFi.h>
#include <WiFiClientSecure.h>
#include "secrets.h"
#include <Wire.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <SparkFun_BMI270_Arduino_Library.h>
#include <VL53L1X.h>                      // Pololu library

const char* TOPIC = "college/sensor/vansh247/data";

#define RED   32
#define GREEN 33
#define BLUE  27

WiFiClientSecure net;
PubSubClient mqtt(net);
BMI270 imu;
VL53L1X tof;

float peak[6], peakDev = -1;              // strongest jolt since last publish
int distanceMm = -1;                      // -1 means no valid reading
unsigned long lastRead, lastSend, lastRetry, lastTof;
bool imuOk = true;

void setColor(bool r, bool g, bool b) {
  digitalWrite(RED, r);
  digitalWrite(GREEN, g);
  digitalWrite(BLUE, b);
}

void updateLed() {
  bool tofOk = millis() - lastTof < 500;

  if (!imuOk || !tofOk)               setColor(1, 0, 0);  // sensor fault
  else if (WiFi.status() != WL_CONNECTED) setColor(0, 0, 1);  // looking for Wi-Fi
  else if (!mqtt.connected())         setColor(1, 0, 1);  // MQTT fault (magenta)
  else                                setColor(0, 1, 0);  // all good
}

void setup() {
  Serial.begin(115200);
  pinMode(RED, OUTPUT);
  pinMode(GREEN, OUTPUT);
  pinMode(BLUE, OUTPUT);
  setColor(1, 0, 0);                      // starting

  Wire.begin(13, 14);                     // BMI270
  Wire1.begin(25, 26);                    // VL53L1X

  while (imu.beginI2C(0x68, Wire) != BMI2_OK && imu.beginI2C(0x69, Wire) != BMI2_OK) {
    Serial.println("BMI270 not found");
    delay(1000);
  }
  tof.setBus(&Wire1);
  tof.setTimeout(500);
  while (!tof.init()) { Serial.println("VL53L1X not found"); delay(1000); }
  tof.setDistanceMode(VL53L1X::Short);    // up to about 1.3 m, fast
  tof.setMeasurementTimingBudget(20000);
  tof.startContinuous(25);
  lastTof = millis();

  WiFi.begin(SSID, PASS);
  net.setInsecure();                      // encrypted, server certificate not checked
  mqtt.setServer(MQTT_HOST, 8883);
  mqtt.setBufferSize(384);
}

void connectIfNeeded() {
  if (mqtt.connected() || millis() - lastRetry < 3000) return;
  lastRetry = millis();
  if (WiFi.status() != WL_CONNECTED) { Serial.println("Waiting for Wi-Fi"); return; }
  String id = "esp32-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  Serial.println(mqtt.connect(id.c_str(), MQTT_USER, MQTT_PASS) ? "MQTT connected" : "MQTT failed");
}

void loop() {
  connectIfNeeded();
  mqtt.loop();

  if (tof.dataReady()) {
    tof.read(false);
    if (tof.last_status == 0) {           // sensor answered
      lastTof = millis();
      distanceMm = tof.ranging_data.range_status == VL53L1X::RangeValid ? tof.ranging_data.range_mm : -1;
    }
  }

  if (millis() - lastRead >= 10) {        // read IMU at 100 Hz
    lastRead = millis();
    imuOk = imu.getSensorData() == BMI2_OK;
    if (imuOk) {
      float v[6] = { imu.data.accelX * 9.81f, imu.data.accelY * 9.81f, imu.data.accelZ * 9.81f,
                     imu.data.gyroX, imu.data.gyroY, imu.data.gyroZ };
      float dev = fabsf(sqrtf(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]) - 9.81f);
      if (dev > peakDev) { peakDev = dev; memcpy(peak, v, sizeof(v)); }
    }
  }

  if (millis() - lastSend >= 100 && peakDev >= 0) {
    lastSend = millis();
    const char* keys[6] = {"accel_x","accel_y","accel_z","gyro_x","gyro_y","gyro_z"};
    JsonDocument doc;
    doc["distance_mm"] = distanceMm;
    for (int i = 0; i < 6; i++) doc[keys[i]] = peak[i];
    char out[320];
    serializeJson(doc, out);
    if (mqtt.connected()) mqtt.publish(TOPIC, out);
    peakDev = -1;
  }

  updateLed();
}