# Road monitor program map

```mermaid
mindmap
  root((Road monitor))
    Collect
      ESP32 or Pico 2 W
        BMI270 peak motion
        VL53L1X distance
        MQTT sensor topic
      Phone recorder
        Timestamped camera clips and GPS track
        HTTPS uploads to laptop
      GPS-only phone page
        MQTT GPS topic
    Run on laptop
      Configure token and dashboard login
      Flask server
        MQTT subscriber and GPS publisher
        Sensor CSV and clip storage
        Dashboard API
      Dashboard
        Route and speed
        Sensor plots and saved clips
    Reach the recorder
      Local HTTPS
      Optional Cloudflare Quick Tunnel
      Optional GitHub Pages frontend
    Work offline
      Serial CSV capture
      Prepare YOLO dataset
      Train and run pothole detectors
```

## Follow a reading

Run one sensor board at a time. Both sketches read the IMU at a target of 100 Hz and publish the strongest jolt in each 100 ms window with the latest distance. The laptop subscribes to the sensor and GPS topics on the public HiveMQ broker. For each sensor message, it appends a row to `dataset/gps_data/log.csv`, adding coordinates when a recent GPS fix is available.

| Program | Role |
|---|---|
| [ESP32 sketch](../../monitor/esp32_sensors/esp32_sensors.ino) and [Pico sketch](../../monitor/pico_sensors/pico_sensors.ino) | Read the two sensors, drive the status LED, and publish to `college/sensor/vansh247/data`. See the [Pico circuit diagram](../diagrams/pico-2-w-wiring.svg). |
| [Phone recorder](../../index.html) | Shows the camera preview, sends fixes to `/gps`, and uploads video segments and their GPS tracks to `/upload`. |
| [GPS-only sender](../../phone_gps.html) | Publishes phone fixes directly to the selected MQTT GPS topic using secure WebSockets. |
| [Laptop server](../../monitor/server.py) | Republishes recorder fixes to MQTT, combines incoming GPS and sensor data, and saves clips and metadata under `dataset/recordings/`. Serves the dashboard, recorder, and APIs. |
| [Login](../../monitor/templates/login.html), [dashboard](../../monitor/static/dashboard.html), and [plots](../../monitor/static/sensor-plots.js) | Sign in, poll the laptop APIs, and show GPS, motion, distance, and clips. The pages share the [dashboard stylesheet](../../monitor/static/dashboard.css). |
| [Token setup](../../monitor/configure_mqtt.py) and [login setup](../../monitor/configure_dashboard.py) | Create the local recorder access token and the dashboard account with its password hash. |
| [Windows launcher](../../run_internet.bat) and [PowerShell launcher](../../run_internet.ps1) | Start or reuse the laptop server, open a temporary public HTTPS tunnel, and wait for the recorder to respond. |
| [Pages workflow](../../.github/workflows/pages.yml) | Publishes the static phone pages and recorder design assets. The laptop still receives the uploads. |

## Offline dataset and model tools

| Program | Input and output |
|---|---|
| [Serial logger](../../dataset/save_csv.py) | Takes a serial port and output folder, then writes compatible nine-column serial rows to a timestamped CSV. The current board sketches send sensor readings over MQTT. |
| [Dataset preparation](../../dataset/prepare_yolo_split.py) | Pairs images with XML annotations, converts bounding boxes to YOLO labels, and writes train, validation, and test splits plus `dataset/yolo/data.yaml`. |
| [YOLOv8 CLI](../../models/yolo_v8) | Trains from a selected dataset or runs detection with supplied weights and an image, video, or camera source. |
| [YOLO26 script](../../models/yolo26.py) | Trains and validates using `dataset/data.yaml`, saves the best weights, or runs detection. The [training commands](../../models/commands.txt) include examples using the split tool’s `dataset/yolo/data.yaml`. |
