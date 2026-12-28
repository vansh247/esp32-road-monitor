"""Combined laptop server for the phone camera and ESP32 GPS/sensor monitor."""
import csv
import json
import re
import socket
import threading
from collections import deque
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, request, send_from_directory

BROKER = "broker.hivemq.com"
BASE = "college/sensor/vansh247"
GPS_KEYS = ("latitude", "longitude", "accuracy", "speed")
AXES = ("accel_x", "accel_y", "accel_z", "gyro_x", "gyro_y", "gyro_z")
ROOT = Path(__file__).resolve().parents[1]
SAVE = ROOT / "dataset" / "recordings"
VIDEOS, LOCATION = SAVE / "videos", SAVE / "location"
LOG_PATH = ROOT / "dataset" / "gps_data" / "log.csv"
VIDEOS.mkdir(parents=True, exist_ok=True)
LOCATION.mkdir(parents=True, exist_ok=True)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
lock = threading.Lock()
route = deque(maxlen=20000)
samples = deque(maxlen=200)
last_gps = None
last_sensor = None
new_file = not LOG_PATH.exists() or LOG_PATH.stat().st_size == 0
log = LOG_PATH.open("a", newline="", encoding="utf-8")
writer = csv.writer(log)
if new_file:
    writer.writerow(["time", *GPS_KEYS, "distance_mm", *AXES])
    log.flush()


def on_connect(client, userdata, flags, reason_code, properties):
    print("MQTT connected:", reason_code)
    client.subscribe([(f"{BASE}/gps", 0), (f"{BASE}/data", 0)])


def on_message(client, userdata, message):
    global last_gps, last_sensor
    try:
        data = json.loads(message.payload)
        with lock:
            if message.topic.endswith("/gps"):
                point = {key: float(data.get(key, 0) or 0) for key in GPS_KEYS}
                point["time"] = data.get("time") or datetime.now().isoformat(timespec="seconds")
                if -90 <= point["latitude"] <= 90 and -180 <= point["longitude"] <= 180:
                    route.append(point)
                    last_gps = point
            else:
                sensor = {key: float(data[key]) for key in (*AXES, "distance_mm")}
                sensor["time"] = datetime.now().isoformat(timespec="seconds")
                samples.append(sensor)
                last_sensor = sensor
                gps = last_gps or {}
                writer.writerow([sensor["time"], *[gps.get(k, "") for k in GPS_KEYS],
                                 sensor["distance_mm"], *[sensor[k] for k in AXES]])
                log.flush()
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print("Ignoring invalid MQTT message:", exc)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message
client.connect_async(BROKER, 1883)
client.loop_start()


@app.after_request
def allow_phone_page(response):
    origin = request.headers.get("Origin", "")
    if origin.endswith(".github.io"):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


@app.route("/gps", methods=["POST", "OPTIONS"])
def gps():
    if request.method == "OPTIONS":
        return "", 204
    data = request.get_json(silent=True) or {}
    try:
        payload = {"latitude": float(data["lat"]), "longitude": float(data["lon"]),
                   "accuracy": float(data.get("acc") or 0), "speed": float(data.get("speed") or 0),
                   "time": data.get("time") or datetime.now().isoformat(timespec="seconds")}
    except (KeyError, TypeError, ValueError):
        return jsonify(error="GPS payload needs numeric lat and lon"), 400
    client.publish(f"{BASE}/gps", json.dumps(payload))
    return jsonify(ok=True)


@app.route("/upload", methods=["POST", "OPTIONS"])
def upload():
    if request.method == "OPTIONS":
        return "", 204
    video = request.files.get("video")
    if video is None or not video.filename:
        return jsonify(error="video file is required"), 400
    name = re.sub(r"[^\w.-]", "_", Path(video.filename).name)
    if not name:
        return jsonify(error="invalid filename"), 400
    video.save(VIDEOS / name)
    meta = request.form.get("meta", "{}")
    try:
        json.loads(meta)
    except json.JSONDecodeError:
        meta = "{}"
    (LOCATION / f"{Path(name).stem}.json").write_text(meta, encoding="utf-8")
    print("saved", name)
    return jsonify(ok=True, name=name)


@app.get("/api/state")
def state():
    with lock:
        return jsonify(route=list(route), samples=list(samples), last_gps=last_gps,
                       last_sensor=last_sensor)


@app.get("/api/videos")
def videos():
    result = []
    for path in sorted(VIDEOS.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True):
        if path.is_file() and path.suffix.lower() in {".mp4", ".webm", ".mov"}:
            meta_path = LOCATION / f"{path.stem}.json"
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            except (OSError, json.JSONDecodeError):
                meta = {}
            result.append({"name": path.name, "url": f"/videos/{path.name}", "meta": meta})
    return jsonify(result)


@app.get("/videos/<path:name>")
def video_file(name):
    return send_from_directory(VIDEOS, name)


@app.get("/")
def dashboard():
    return send_from_directory(app.static_folder, "dashboard.html")


@app.get("/phone")
def phone():
    return send_from_directory(ROOT, "index.html")


if __name__ == "__main__":
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        sock.close()
    print(f"\nUnified dashboard: https://127.0.0.1:5000/")
    print(f"Phone recorder:    https://{ip}:5000/phone")
    print(f"CSV log:           {LOG_PATH}\n")
    app.run(host="0.0.0.0", port=5000, ssl_context="adhoc", threaded=True)
