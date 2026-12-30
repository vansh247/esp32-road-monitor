# Combined ESP32 GPS, phone camera, and pothole monitor

## Setup secrets first
Copy `secrets.example.json` to `secrets.json`, and `esp32_sensors/secrets.example.h` to
`esp32_sensors/secrets.h`, then set the server token and Wi-Fi credentials. The ESP32 and laptop use the public test broker broker.hivemq.com on TLS port 8883. The GPS sender uses secure WebSockets on port 8884. Anyone can read or publish sensor and GPS messages on these topics.

## 1. Pick an ID
The sketch and combined server currently use `vansh247` as their MQTT ID. If you
change it, update `TOPIC` in `esp32_sensors/esp32_sensors.ino` and `BASE` in `server.py`.

## 2. Wiring
| Sensor | SDA | SCL | Power |
|---|---|---|---|
| BMI270 | GPIO 13 | GPIO 14 | 3V3, GND |
| VL53L1X | GPIO 25 | GPIO 26 | 3V3, GND |

## 3. ESP32
In Arduino IDE install: PubSubClient, ArduinoJson (v7), SparkFun BMI270, VL53L1X (by Pololu).
Set the hotspot name and password, upload, open Serial Monitor at 115200.
The hotspot must be on **2.4 GHz**.

## 4. Phone page
The phone recorder is served by the combined laptop server at `/phone`. Open it in
Chrome using the laptop address, accept the certificate warning, and allow camera and
location access.

To publish the recorder on GitHub Pages, push this project to a GitHub repository with
the included `.github/workflows/pages.yml`. In the repository settings, set **Pages >
Build and deployment > Source** to **GitHub Actions**. The workflow publishes the root
`index.html` as the recorder page and `phone_gps.html` as the GPS-only page.

## 5. Laptop
The combined dashboard and phone recorder run from this `monitor` folder:

    pip install -r requirements.txt
    python server.py

Open `https://127.0.0.1:5000/` on the laptop for the live map, latest sensor readings,
and saved clips. To start the server and public tunnel together, double-click
`run_internet.bat`. It creates a Python environment, installs the requirements,
prints a temporary public phone-page URL, and opens it. Keep its window open while
recording. GitHub Pages hosts the
web page; the laptop server receives and stores the GPS and video data.
The server stores recordings in `dataset/recordings` and the sensor CSV at
`dataset/gps_data/log.csv`.

## Privacy
Keep `secrets.h`, `secrets.json` and your phone page link (it contains the token) private.
