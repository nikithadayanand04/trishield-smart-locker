"""
TriShield Smart Locker — Flask + Socket.IO backend.

Glues the static HTML/CSS/JS dashboard (client-side 'socket.io.min.js') to
the physical ESP32/Arduino hardware stack (via hardware_bridge.py) and the
Firebase-backed user/audit database (via db_handler.py).

Run with:
    python server.py
"""

import os

from flask import Flask, jsonify, request, send_from_directory
from flask_socketio import SocketIO

import hardware_bridge
from db_handler import get_audit_log, update_user_credentials

app = Flask(__name__, static_folder="static", static_url_path="/static")

# Built React dashboard takes precedence over the legacy static dashboard.
DASHBOARD_DIST = os.path.join(os.path.dirname(__file__), "dashboard", "dist")

# 'threading' async mode keeps the blocking pyserial / OpenCV /
# face_recognition hardware loops on real OS threads (started in
# hardware_bridge.init) without needing eventlet/gevent monkey-patching,
# while Flask-SocketIO still serves the dashboard over HTTP + WebSocket
# concurrently and without blocking on hardware I/O.
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")


# =========================================================================
# STATIC FILE SERVICE
# =========================================================================
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_dashboard(path):
    """Serve the built React dashboard if it exists, otherwise fall back to
    the legacy static dashboard. REST endpoints are registered before this
    catch-all and take precedence."""
    if path and os.path.isfile(os.path.join(DASHBOARD_DIST, path)):
        return send_from_directory(DASHBOARD_DIST, path)
    if os.path.isfile(os.path.join(DASHBOARD_DIST, "index.html")):
        return send_from_directory(DASHBOARD_DIST, "index.html")
    return app.send_static_file(path or "index.html")


# =========================================================================
# REST ENDPOINTS
# =========================================================================
@app.route("/register", methods=["POST"])
def register():
    """
    Accepts { user_id, pin, mobile, emergency, normal_slot, duress_slot }
    from the Register tab and commits it to Firebase. Face encoding capture
    continues to happen separately via onboard_user.py (webcam capture is
    not transmitted in this JSON payload), so this merge-updates the user
    node instead of overwriting it.
    """
    payload = request.get_json(silent=True) or {}

    user_id = str(payload.get("user_id", "")).strip()
    pin = str(payload.get("pin", "")).strip()
    mobile = str(payload.get("mobile", "")).strip()
    emergency = str(payload.get("emergency", "")).strip()
    normal_slot = payload.get("normal_slot")
    duress_slot = payload.get("duress_slot")

    if not user_id or not pin:
        return jsonify(ok=False, error="user_id and pin are required"), 400

    try:
        update_user_credentials(
            user_id=user_id,
            pin=pin,
            mobile=mobile,
            emergency=emergency,
            normal_fp_id=normal_slot,
            duress_fp_id=duress_slot,
        )
        return jsonify(ok=True)
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500


@app.route("/audit_log", methods=["GET"])
def audit_log():
    """Returns the historical access log as a JSON array for the Audit Log tab."""
    try:
        return jsonify(get_audit_log())
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500


# =========================================================================
# SOCKET.IO EVENTS
# =========================================================================
@socketio.on("connect")
def on_connect():
    print("[SOCKET] Dashboard client connected.")


@socketio.on("disconnect")
def on_disconnect():
    print("[SOCKET] Dashboard client disconnected.")


@socketio.on("start_access")
def on_start_access(data=None):
    """Triggers the physical hardware loop (initial command to the ESP32/Arduino array)."""
    hardware_bridge.handle_start_access(data)


@socketio.on("reset")
def on_reset(data=None):
    """Resets the serial/I2C buses and tells the frontend to close all virtual doors."""
    hardware_bridge.handle_reset(data)


if __name__ == "__main__":
    # Fails fast if the Arduino serial port is unavailable (see hardware_bridge.init).
    hardware_bridge.init(socketio)

    print("[SERVER] TriShield dashboard live at http://localhost:5000")
    socketio.run(app, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)
