import serial
import cv2
import face_recognition
import numpy as np
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import json
import requests  # Added for Twilio API REST interaction
from db_handler import register_user_to_db, get_user_profile, verify_user_pin, log_access_attempt

# =========================================================================
# CONFIGURATION & ALERT TARGETS
# =========================================================================
from settings import ARDUINO_PORT, BAUD_RATE, FACE_TOLERANCE as TOLERANCE, open_camera
CURRENT_USER_ID = "user_01" 

# Twilio credentials and alert numbers come from settings.py / .env
from settings import (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER,
                      OWNER_NUMBER as ACTUAL_OWNER_NUMBER, EMERGENCY_NUMBER)

try:
    arduino = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
    print(f"[SUCCESS] Deep Learning Cloud Bridge linked on {ARDUINO_PORT}")
except Exception as e:
    print(f"[ERROR] Serial connection failure on {ARDUINO_PORT}: {e}")
    exit()

# =========================================================================
# TWILIO MESSAGE ENGINE
# =========================================================================
def send_security_sms(to_number, message_body):
    """Dispatches a priority security alert SMS via the Twilio API Gateway"""
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
    payload = {
        "To": to_number,
        "From": TWILIO_NUMBER,
        "Body": message_body
    }
    try:
        response = requests.post(url, data=payload, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN))
        if response.status_code in [200, 201]:
            print(f"[SECURITY SMS] Alert delivered successfully to {to_number}")
        else:
            print(f"[TWILIO ERROR] Status {response.status_code}: {response.text}")
    except Exception as e:
        print(f"[SMS CRITICAL FAILURE] Unable to reach gateway: {e}")

# =========================================================================
# LIGHTWEIGHT HTTP SERVER FOR ESP32 COMMUNICATION
# =========================================================================
class ESP32RequestHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        global CURRENT_USER_ID
        if self.path == "/verify_pin":
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length).decode('utf-8')
            
            try:
                data = json.loads(post_data)
                input_user = data.get("user_id", "user_01")
                input_pin = data.get("pin", "")
                
                print(f"\n[ESP32 REQUEST] Validating PIN entry for: {input_user}")
                
                if verify_user_pin(input_user, input_pin):
                    CURRENT_USER_ID = input_user 
                    
                    self.send_response(200) 
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(b'{"status":"PIN_OK"}')
                    print("[SUCCESS] PIN matches cloud records.")
                else:
                    self.send_response(401) 
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(b'{"status":"PIN_WRONG"}')
                    print("[DENIED] Invalid PIN string entered.")
                    log_access_attempt(input_user, False, False, False, False, "REJECTED_INVALID_PIN")
                    
                    # 🛑 TRESPASS SPOT 1: Invalid PIN entry on Keypad
                    trespass_msg = f"🛑 [SECURITY WARN] Trespass Attempt detected on Smart Locker! Invalid PIN entry on Keypad."
                    send_security_sms(ACTUAL_OWNER_NUMBER, trespass_msg)
                    
            except Exception as e:
                self.send_response(400)
                self.end_headers()

def start_http_server():
    server = HTTPServer(('0.0.0.0', 8080), ESP32RequestHandler)
    print("[SERVER] ESP32 Wireless Validation Endpoint active on Port 8080")
    server.serve_forever()

server_thread = threading.Thread(target=start_http_server, daemon=True)
server_thread.start()

# =========================================================================
# COMPUTER VISION OPERATIONS
# =========================================================================
def run_face_verification(stored_encoding_list):
    if not stored_encoding_list: return False
    known_vector = np.array(stored_encoding_list)
    
    cap = open_camera(cv2)
    if not cap.isOpened():
        print("[CAMERA ERROR] Failed to access primary webcam index 0.")
        return False
        
    cv2.namedWindow("Firebase Cloud Core Validation Terminal", cv2.WINDOW_AUTOSIZE)
    cv2.startWindowThread() 
    
    start_time = time.time()
    verified = False
    
    print("[CAMERA LAUNCH] Vision interface active. Searching for facial match vectors...")
    
    while time.time() - start_time < 15:
        ret, frame = cap.read()
        if not ret: continue
        
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        locations = face_recognition.face_locations(rgb_frame)
        encodings = face_recognition.face_encodings(rgb_frame, locations)
        
        for current_encoding in encodings:
            results = face_recognition.compare_faces([known_vector], current_encoding, tolerance=TOLERANCE)
            if results[0]: 
                verified = True
                break
                
        cv2.putText(frame, "SCANNING FACE FOR VAULT ACCESS", (20, 40), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        cv2.imshow("Firebase Cloud Core Validation Terminal", frame)
        
        if (cv2.waitKey(1) & 0xFF == 27) or verified: 
            break
        
    cap.release()
    cv2.destroyAllWindows()
    
    for _ in range(5): 
        cv2.waitKey(1) 
        
    return verified

# =========================================================================
# THREADED ASYNCHRONOUS WORKER
# =========================================================================
def verification_worker(user_id):
    try:
        print(f"[CLOUD RETRIEVAL] Querying Firebase node for: {user_id}...")
        profile = get_user_profile(user_id)
        
        if profile and "face_encoding" in profile:
            print("[CLOUD DATA FOUND] Verification vector extracted. Booting camera array...")
            if run_face_verification(profile["face_encoding"]):
                print("[MATCH FOUND] Sending authenticated unlock signal to Uno...")
                arduino.write(b"FACE_VERIFIED\r\n")
                arduino.flush()
            else:
                print("[DENIED] Face verification failed to match cloud vector.")
                arduino.write(b"FACE_FAILED\r\n")
                arduino.flush()
                log_access_attempt(user_id, True, False, False, False, "REJECTED_FACE_FAILURE")
                
                # 🛑 TRESPASS SPOT 2: Bypassed PIN, but explicitly failed Face ID matching
                trespass_msg = f"🛑 [SECURITY WARN] Trespass Attempt! Face scanner authentication failed to match registered profile."
                send_security_sms(ACTUAL_OWNER_NUMBER, trespass_msg)
        else:
            print(f"[ERROR] Target node layout properties missing for {user_id} on remote server.")
    except Exception as e:
        print(f"[WORKER ERROR] Background validation execution fault: {e}")

# =========================================================================
# ARDUINO LOOP MONITOR
# =========================================================================
while True:
    if arduino.in_waiting > 0:
        try:
            raw_line = arduino.readline().decode('utf-8', errors='ignore').strip()
            if not raw_line: continue
            print(f"[UNO DATA]: {raw_line}")
            
            if raw_line == "ACTION:VERIFY_FACE":
                worker = threading.Thread(target=verification_worker, args=(CURRENT_USER_ID,), daemon=True)
                worker.start()
                    
            elif "[INFO] Authentication clear." in raw_line:
                log_access_attempt(CURRENT_USER_ID, True, True, True, False, "GRANTED")
                print("[SYSTEM NOTICE] Safe full access granted.")
                
            # 🚨 SCENARIO A: Duress fingerprint verified by Uno (Slot > 10 scanned)
            elif "[ALERT] Duress active." in raw_line:
                log_access_attempt(CURRENT_USER_ID, True, True, True, True, "DURESS_ALERT")
                
                duress_msg = "⚠️ [CRITICAL ALERT] Smart Locker Duress Mode Activated! Forced entry suspected at vault core."
                send_security_sms(EMERGENCY_NUMBER, duress_msg)
                
            # 🛑 TRESPASS SPOT 3: Catches the new timeout/abandonment escape strings from your Uno
            elif "[TRESPASS]" in raw_line:
                log_access_attempt(CURRENT_USER_ID, True, False, False, False, "TRESPASS_ABANDONED")
                
                abandon_msg = "🛑 [SECURITY WARN] Someone bypassed your PIN but abandoned or failed the hardware steps!"
                send_security_sms(ACTUAL_OWNER_NUMBER, abandon_msg)
                
        except Exception as err:
            print(f"[SYSTEM ERROR]: {err}")
            break