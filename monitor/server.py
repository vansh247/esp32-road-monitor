"""Combined laptop server for the phone camera and ESP32 GPS/sensor monitor."""
import csv
import hmac
import json
import re
import secrets
import socket
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, render_template, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash
from werkzeug.serving import ThreadedWSGIServer

BASE = "college/sensor/vansh247"
GPS_KEYS = ("latitude", "longitude", "accuracy", "speed")
AXES = ("accel_x", "accel_y", "accel_z", "gyro_x", "gyro_y", "gyro_z")
ROOT = Path(__file__).resolve().parents[1]
SECRETS = json.loads((ROOT / "monitor" / "secrets.json").read_text(encoding="utf-8"))
TOKEN = SECRETS["token"]
GPS_MAX_AGE = 5  # seconds
SAVE = ROOT / "dataset" / "recordings"
VIDEOS, LOCATION = SAVE / "videos", SAVE / "location"
LOG_PATH = ROOT / "dataset" / "gps_data" / "log.csv"
VIDEOS.mkdir(parents=True, exist_ok=True)
LOCATION.mkdir(parents=True, exist_ok=True)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = secrets.token_bytes(32)
app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
LOGIN_FILE = ROOT / "monitor" / "dashboard_login" / "secrets.json"
lock = threading.Lock()
route = deque(maxlen=20000)
samples = deque(maxlen=200)
last_gps = None
last_sensor = None
last_gps_at = 0.0
log_failed = False


def record_sensor(sensor, gps):
    global log_failed
    try:
        with LOG_PATH.open("a", newline="", encoding="utf-8") as log:
            writer = csv.writer(log)
            if log.tell() == 0:
                writer.writerow(["time", *GPS_KEYS, "distance_mm", *AXES])
            writer.writerow([sensor["time"], *[gps.get(k, "") for k in GPS_KEYS],
                             sensor["distance_mm"], *[sensor[k] for k in AXES]])
    except OSError as exc:
        if not log_failed:
            app.logger.warning("Sensor CSV write failed: %s", exc)
        log_failed = True
    else:
        if log_failed:
            app.logger.warning("Sensor CSV recording resumed")
        log_failed = False


def on_connect(client, userdata, flags, reason_code, properties):
    print("MQTT connected:", reason_code)
    client.subscribe([(f"{BASE}/gps", 0), (f"{BASE}/data", 0)])


def on_message(client, userdata, message):
    global last_gps, last_sensor, last_gps_at
    try:
        data = json.loads(message.payload)
        with lock:
            if message.topic.endswith("/gps"):
                point = {key: float(data.get(key, 0) or 0) for key in GPS_KEYS}
                point["time"] = data.get("time") or datetime.now().isoformat(timespec="seconds")
                if -90 <= point["latitude"] <= 90 and -180 <= point["longitude"] <= 180:
                    route.append(point)
                    last_gps = point
                    last_gps_at = time.monotonic()
            else:
                sensor = {key: float(data[key]) for key in (*AXES, "distance_mm")}
                sensor["time"] = datetime.now().isoformat(timespec="seconds")
                samples.append(sensor)
                last_sensor = sensor
                fresh = last_gps and time.monotonic() - last_gps_at <= GPS_MAX_AGE
                gps = last_gps if fresh else {}
        if message.topic.endswith("/data"):
            record_sensor(sensor, gps)
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print("Ignoring invalid MQTT message:", exc)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message
client.tls_set()


@app.before_request
def check_token():
    if request.endpoint == "static" and request.view_args["filename"] in {"dashboard.css", "canyon-road.webp"}:
        return None
    if request.method == "OPTIONS" or request.path == "/phone":
        return None
    given = (request.headers.get("X-Token") or request.args.get("token")
             or request.cookies.get("token") or "")
    if session.get("signed_in"):
        return None
    if request.path == "/" and request.method == "POST":
        try:
            account = json.loads(LOGIN_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            account = None
        if (account and request.form.get("username") == account["username"]
                and check_password_hash(account["hash"], request.form.get("password", ""))):
            session["signed_in"] = True
            return None
        given = ""
    if not given or not hmac.compare_digest(given.encode(), TOKEN.encode()):
        if request.path == "/" and request.method in {"GET", "POST"}:
            notice = ""
            if not LOGIN_FILE.exists():
                notice = "Set your dashboard login in the local setup window first."
            elif request.method == "POST":
                notice = "Incorrect username or password."
            return render_template("login.html", notice=notice), 401, {"Cache-Control": "no-store"}
        return jsonify(error="missing or wrong token"), 401


@app.after_request
def allow_phone_page(response):
    origin = request.headers.get("Origin", "")
    if origin == "https://vansh247.github.io":
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Token"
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
        fresh_gps = last_gps if last_gps and time.monotonic() - last_gps_at <= GPS_MAX_AGE else None
        return jsonify(route=list(route), samples=list(samples), last_gps=fresh_gps,
                       last_sensor=last_sensor, mqtt_connected=client.is_connected())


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


@app.route("/", methods=["GET", "POST"])
def dashboard():
    if request.method == "POST" or request.args.get("token"):
        response = redirect("/", code=303)
        session["signed_in"] = True
        return response
    return send_from_directory(app.static_folder, "dashboard.html")


@app.get("/gps-sender")
def gps_sender():
    return send_from_directory(ROOT, "phone_gps.html")


@app.get("/phone")
def phone():
    return send_from_directory(ROOT, "index.html")


class MonitorServer(ThreadedWSGIServer):
    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


if __name__ == "__main__":
    server = MonitorServer("0.0.0.0", 5000, app, ssl_context="adhoc")
    client.connect_async("broker.hivemq.com", 8883)
    client.loop_start()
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
    server.serve_forever()
