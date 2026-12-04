"""
Hardware Bridge — glues the TriShield Socket.IO dashboard to the physical
ESP32 (PIN keypad) + Arduino Uno (Face ID trigger + R307 fingerprint) stack.

Design notes:
- The Arduino serial monitor, the ESP32 PIN-validation HTTP listener, and the
  OpenCV face verification worker all run on real OS threads (not eventlet/
  greenlet cooperative tasks) because pyserial / OpenCV / face_recognition
  perform blocking, non-cooperative I/O. Flask-SocketIO's `socketio.emit()`
  is thread-safe and can be called from any background thread.
- Fails fast (mirrors the original camera_bridge.py) if the Arduino serial
  port cannot be opened, since the dashboard has no meaningful function
  without the physical hardware attached.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import cv2
import face_recognition
import numpy as np
import requests
import serial

from db_handler import get_user_profile, log_access_attempt, verify_user_pin

# =========================================================================
# CONFIGURATION & ALERT TARGETS
# =========================================================================
# All values come from settings.py (environment variables / local .env file).
from settings import (  # noqa: E402
    ARDUINO_PORT, BAUD_RATE, ESP32_HTTP_PORT, FACE_TOLERANCE as TOLERANCE,
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER, TWILIO_ENABLED,
    OWNER_NUMBER as ACTUAL_OWNER_NUMBER, EMERGENCY_NUMBER, open_camera,
)


# Module-level state populated by init(); shared across the background threads.
_socketio = None
_arduino = None
_current_user_id = "user_01"


def emit_step(step: str, status: str, msg: str = "") -> None:
    """
    Thread-safe broadcast of a locker step update to every connected
    dashboard client: socketio.emit('step', {step, status, msg}).
    """
    if _socketio is None:
        print(f"[STEP] (socketio not attached) {step} -> {status} {msg}")
        return
    _socketio.emit("step", {"step": step, "status": status, "msg": msg})


def emit_audit_refresh() -> None:
    """Tell connected dashboards to reload the audit log after a hardware event."""
    if _socketio is not None:
        _socketio.emit("audit_refresh")


def send_security_sms(to_number: str, message_body: str) -> None:
    """Dispatches a priority security alert SMS via the Twilio API Gateway."""
    if not (TWILIO_ENABLED and to_number):
        print(f"[SMS SKIPPED] Twilio not configured. Would send to {to_number or '(unset)'}: {message_body}")
        return
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
    payload = {"To": to_number, "From": TWILIO_NUMBER, "Body": message_body}
    try:
        response = requests.post(
            url, data=payload, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN), timeout=10
        )
        if response.status_code in (200, 201):
            print(f"[SECURITY SMS] Alert delivered successfully to {to_number}")
        else:
            print(f"[TWILIO ERROR] Status {response.status_code}: {response.text}")
    except Exception as exc:
        print(f"[SMS CRITICAL FAILURE] Unable to reach gateway: {exc}")


# =========================================================================
# LIGHTWEIGHT HTTP SERVER FOR ESP32 (PIN) COMMUNICATION
# =========================================================================
class ESP32RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - silence default access logs
        pass

    def do_POST(self):
        global _current_user_id

        if self.path != "/verify_pin":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length).decode("utf-8")

        try:
            data = json.loads(post_data)
            input_user = data.get("user_id", "user_01")
            input_pin = data.get("pin", "")

            print(f"\n[ESP32 REQUEST] Validating PIN entry for: {input_user}")

            if verify_user_pin(input_user, input_pin):
                _current_user_id = input_user
                emit_step("pin", "ok", "PIN verified — Lock I opening")
                emit_step("face", "pending", "Awaiting face scan on webcam")

                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status":"PIN_OK"}')
                print("[SUCCESS] PIN matches cloud records.")
            else:
                emit_step("pin", "fail", "Invalid PIN")

                self.send_response(401)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status":"PIN_WRONG"}')
                print("[DENIED] Invalid PIN string entered.")

                log_access_attempt(input_user, False, False, False, False, "REJECTED_INVALID_PIN")
                emit_audit_refresh()

                # 🛑 TRESPASS SPOT 1: Invalid PIN entry on Keypad
                send_security_sms(
                    ACTUAL_OWNER_NUMBER,
                    "🛑 [SECURITY WARN] Trespass Attempt detected on Smart Locker! Invalid PIN entry on Keypad.",
                )
        except Exception:
            self.send_response(400)
            self.end_headers()


def _start_esp32_http_server() -> None:
    server = HTTPServer(("0.0.0.0", ESP32_HTTP_PORT), ESP32RequestHandler)
    print(f"[SERVER] ESP32 Wireless Validation Endpoint active on Port {ESP32_HTTP_PORT}")
    server.serve_forever()


# =========================================================================
# COMPUTER VISION OPERATIONS
# =========================================================================
def _run_face_verification(stored_encoding_list) -> bool:
    if not stored_encoding_list:
        return False
    known_vector = np.array(stored_encoding_list)

    cap = open_camera(cv2)
    if not cap.isOpened():
        print("[CAMERA ERROR] Failed to access primary webcam index 0.")
        return False

    cv2.namedWindow("TriShield Face Verification", cv2.WINDOW_AUTOSIZE)
    cv2.startWindowThread()

    start_time = time.time()
    verified = False

    print("[CAMERA LAUNCH] Vision interface active. Searching for facial match vectors...")

    while time.time() - start_time < 15:
        ret, frame = cap.read()
        if not ret:
            continue

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        locations = face_recognition.face_locations(rgb_frame)
        encodings = face_recognition.face_encodings(rgb_frame, locations)

        for current_encoding in encodings:
            results = face_recognition.compare_faces([known_vector], current_encoding, tolerance=TOLERANCE)
            if results[0]:
                verified = True
                break

        cv2.putText(
            frame, "SCANNING FACE FOR VAULT ACCESS", (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2,
        )
        cv2.imshow("TriShield Face Verification", frame)

        if (cv2.waitKey(1) & 0xFF == 27) or verified:
            break

    cap.release()
    cv2.destroyAllWindows()
    for _ in range(5):
        cv2.waitKey(1)

    return verified


def _face_verification_worker(user_id: str) -> None:
    try:
        emit_step("face", "waiting", "Webcam open — scanning face for match")
        print(f"[CLOUD RETRIEVAL] Querying Firebase node for: {user_id}...")
        profile = get_user_profile(user_id)

        if profile and "face_encoding" in profile:
            print("[CLOUD DATA FOUND] Verification vector extracted. Booting camera array...")
            if _run_face_verification(profile["face_encoding"]):
                print("[MATCH FOUND] Sending authenticated unlock signal to Uno...")
                _arduino.write(b"FACE_VERIFIED\r\n")
                _arduino.flush()
                emit_step("face", "ok", "Face verified — Lock II opening")
                emit_step("fingerprint", "pending", "Place fingerprint on sensor")
            else:
                print("[DENIED] Face verification failed to match cloud vector.")
                _arduino.write(b"FACE_FAILED\r\n")
                _arduino.flush()
                emit_step("face", "fail", "Face did not match")
                log_access_attempt(user_id, True, False, False, False, "REJECTED_FACE_FAILURE")
                emit_audit_refresh()

                # 🛑 TRESPASS SPOT 2: Bypassed PIN, but failed Face ID matching
                send_security_sms(
                    ACTUAL_OWNER_NUMBER,
                    "🛑 [SECURITY WARN] Trespass Attempt! Face scanner authentication failed to match registered profile.",
                )
        else:
            print(f"[ERROR] Target node layout properties missing for {user_id} on remote server.")
            emit_step("face", "fail", "No face profile on record")
    except Exception as exc:
        print(f"[WORKER ERROR] Background validation execution fault: {exc}")
        emit_step("face", "fail", "Face verification error")


# =========================================================================
# ARDUINO SERIAL LOOP MONITOR
# =========================================================================
def _arduino_monitor_loop() -> None:
    global _current_user_id

    while True:
        try:
            if _arduino.in_waiting > 0:
                raw_line = _arduino.readline().decode("utf-8", errors="ignore").strip()
                if not raw_line:
                    continue
                print(f"[UNO DATA]: {raw_line}")

                if raw_line == "ACTION:VERIFY_FACE":
                    emit_step("face", "waiting", "Webcam opening for face recognition...")
                    worker = threading.Thread(
                        target=_face_verification_worker, args=(_current_user_id,), daemon=True
                    )
                    worker.start()

                elif "[INFO] Authentication clear." in raw_line:
                    emit_step(
                        "fingerprint",
                        "normal",
                        "Normal fingerprint matched — all locks opening",
                    )
                    log_access_attempt(_current_user_id, True, True, True, False, "GRANTED")
                    emit_audit_refresh()
                    print("[SYSTEM NOTICE] Safe full access granted.")

                # 🚨 SCENARIO A: Duress fingerprint verified by Uno (e.g. slot > 10 scanned)
                elif "[ALERT] Duress active." in raw_line:
                    emit_step(
                        "fingerprint",
                        "duress",
                        f"Emergency alert sent to {EMERGENCY_NUMBER}",
                    )
                    log_access_attempt(_current_user_id, True, True, True, True, "DURESS_ALERT")
                    emit_audit_refresh()
                    send_security_sms(
                        EMERGENCY_NUMBER,
                        "⚠️ [CRITICAL ALERT] Smart Locker Duress Mode Activated! Forced entry suspected at vault core.",
                    )

                # 🛑 TRESPASS SPOT 3: Timeout/abandonment escape strings from the Uno
                elif "[TRESPASS]" in raw_line:
                    emit_step("fingerprint", "fail", "Sequence abandoned")
                    log_access_attempt(_current_user_id, True, False, False, False, "TRESPASS_ABANDONED")
                    emit_audit_refresh()
                    send_security_sms(
                        ACTUAL_OWNER_NUMBER,
                        "🛑 [SECURITY WARN] Someone bypassed your PIN but abandoned or failed the hardware steps!",
                    )
            else:
                time.sleep(0.05)
        except Exception as err:
            print(f"[SYSTEM ERROR]: {err}")
            break


# =========================================================================
# PUBLIC API — called by server.py
# =========================================================================
def init(socketio) -> None:
    """
    Open the serial link to the Arduino and start all background workers
    (ESP32 PIN HTTP listener + Arduino serial monitor).

    Fails fast (mirrors the original camera_bridge.py) if the hardware
    cannot be reached, since the dashboard has no function without it.
    """
    global _socketio, _arduino

    _socketio = socketio

    try:
        _arduino = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
        print(f"[SUCCESS] TriShield Hardware Bridge linked on {ARDUINO_PORT}")
    except Exception as exc:
        print(f"[ERROR] Serial connection failure on {ARDUINO_PORT}: {exc}")
        raise SystemExit(1)

    threading.Thread(target=_start_esp32_http_server, daemon=True).start()
    threading.Thread(target=_arduino_monitor_loop, daemon=True).start()


def handle_start_access(_data=None) -> None:
    """Kick off the access flow: arm the PIN step and signal the Arduino/ESP32 array."""
    if _arduino is None:
        emit_step("pin", "fail", "Hardware not connected")
        return
    try:
        _arduino.write(b"START\r\n")
        _arduino.flush()
    except Exception as exc:
        print(f"[HARDWARE ERROR] Failed to send START command: {exc}")
    emit_step("pin", "waiting", "Enter PIN on keypad")


def handle_reset(_data=None) -> None:
    """Reset the hardware sequence and tell the frontend to close all doors."""
    if _arduino is not None:
        try:
            _arduino.write(b"RESET\r\n")
            _arduino.flush()
        except Exception as exc:
            print(f"[HARDWARE ERROR] Failed to send RESET command: {exc}")
    if _socketio is not None:
        _socketio.emit("reset_ok")
