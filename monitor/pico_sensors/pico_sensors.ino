#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <SparkFun_BMI270_Arduino_Library.h>
#include <VL53L1X.h>                      // Pololu library
#include "secrets.h"

const char* TOPIC = "college/sensor/vansh247/data";
const int RED = 13, GREEN = 14, BLUE = 15;

WiFiClientSecure net;
PubSubClient mqtt(net);
BMI270 imu;
VL53L1X tof;

float peak[6], peakDev = -1;              // strongest jolt since last publish
int distanceMm = -1;                      // -1 means no valid reading
unsigned long lastRead, lastSend, lastRetry, lastWifi, lastTof;
bool imuOk = true;

void setColor(bool r, bool g, bool b) {
  digitalWrite(RED, r);
  digitalWrite(GREEN, g);
  digitalWrite(BLUE, b);
}

void updateLed() {
  if (!imuOk || millis() - lastTof >= 500) setColor(1, 0, 0);   // sensor fault
  else if (WiFi.status() != WL_CONNECTED)  setColor(0, 0, 1);   // no Wi-Fi
  else if (!mqtt.connected())              setColor(1, 0, 1);   // no MQTT
  else                                     setColor(0, 1, 0);   // all good
}

void startSensors() {
  Wire.setSDA(4);   Wire.setSCL(5);   Wire.begin();     // VL53L1X
  Wire1.setSDA(18); Wire1.setSCL(19); Wire1.begin();    // BMI270

  while (imu.beginI2C(0x68, Wire1) != BMI2_OK && imu.beginI2C(0x69, Wire1) != BMI2_OK) {
    Serial.println("BMI270 not found");
    delay(1000);
  }
  tof.setBus(&Wire);
  tof.setTimeout(500);
  while (!tof.init()) {
    Serial.println("VL53L1X not found");
    delay(1000);
  }
  tof.setDistanceMode(VL53L1X::Short);    // up to about 1.3 m
  tof.setMeasurementTimingBudget(20000);
  tof.startContinuous(25);
  lastTof = millis();
}

void connectIfNeeded() {
  if (mqtt.connected() || millis() - lastRetry < 3000) return;
  lastRetry = millis();

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Waiting for Wi-Fi");
    if (millis() - lastWifi >= 10000) {
      lastWifi = millis();
      WiFi.beginNoBlock(SSID, PASS);
    }
    return;
  }
  String id = String("pico-") + rp2040.getChipID();
  Serial.println(mqtt.connect(id.c_str()) ? "MQTT connected" : "MQTT failed");
}

void readDistance() {
  if (!tof.dataReady()) return;
  tof.read(false);
  if (tof.last_status != 0) return;       // sensor didn't answer
  lastTof = millis();
  bool valid = tof.ranging_data.range_status == VL53L1X::RangeValid;
  distanceMm = valid ? tof.ranging_data.range_mm : -1;
}

void readImu() {
  if (millis() - lastRead < 10) return;   // 100 Hz
  lastRead = millis();
  imuOk = imu.getSensorData() == BMI2_OK;
  if (!imuOk) return;

  float v[6] = { imu.data.accelX * 9.81f, imu.data.accelY * 9.81f, imu.data.accelZ * 9.81f,
                 imu.data.gyroX, imu.data.gyroY, imu.data.gyroZ };
  float dev = fabsf(sqrtf(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]) - 9.81f);
  if (dev > peakDev) {
    peakDev = dev;
    memcpy(peak, v, sizeof(v));
  }
}

void publishData() {
  if (millis() - lastSend < 100 || peakDev < 0) return;
  lastSend = millis();

  const char* keys[6] = {"accel_x", "accel_y", "accel_z", "gyro_x", "gyro_y", "gyro_z"};
  JsonDocument doc;
  doc["distance_mm"] = distanceMm;
  for (int i = 0; i < 6; i++) doc[keys[i]] = peak[i];

  char out[320];
  serializeJson(doc, out);
  if (mqtt.connected()) mqtt.publish(TOPIC, out);
  peakDev = -1;
}

void setup() {
  Serial.begin(115200);
  pinMode(RED, OUTPUT);
  pinMode(GREEN, OUTPUT);
  pinMode(BLUE, OUTPUT);
  setColor(1, 0, 0);                      // starting

  startSensors();

  WiFi.beginNoBlock(SSID, PASS);
  lastWifi = millis();
  net.setInsecure();                      // encrypted, certificate not checked
  mqtt.setServer("broker.hivemq.com", 8883);
  mqtt.setBufferSize(384);
}

void loop() {
  connectIfNeeded();
  mqtt.loop();
  readDistance();
  readImu();
  publishData();
  updateLed();
}