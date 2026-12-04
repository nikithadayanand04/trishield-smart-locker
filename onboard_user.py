import cv2
import face_recognition
import numpy as np
import hashlib
import os
import firebase_admin
from firebase_admin import credentials, db
from firebase_config import SERVICE_ACCOUNT_FILENAME, DATABASE_URL

def connect_to_cloud():
    if not firebase_admin._apps:
        if not os.path.exists(SERVICE_ACCOUNT_FILENAME):
            print(f"\n[CRITICAL ERROR] Cannot find '{SERVICE_ACCOUNT_FILENAME}' in this folder!")
            print("Please place your Firebase JSON key file here and try again.")
            exit()
        cred = credentials.Certificate(SERVICE_ACCOUNT_FILENAME)
        firebase_admin.initialize_app(cred, {"databaseURL": DATABASE_URL})

def get_secure_hash(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()

def run_onboarding():
    print("="*60)
    print("     👑 3-TIER LOCKER SYSTEM - CENTRAL USER ONBOARDING 👑")
    print("="*60)
    
    # 1. Collect identity parameters from the terminal prompt
    user_id = input("\nEnter unique User ID (e.g., user_01): ").strip()
    user_pin = input("Set Master Numeric PIN (e.g., 1234): ").strip()
    mobile_num = input("Enter Primary Mobile Number (+91...): ").strip()
    
    print("\n[STEP 2] Initializing webcam to capture 128-d face mapping...")
    print("--> Look directly at the camera lens with a clear face.")
    input("Press Enter when ready to scan your face...")
    
    cap = cv2.VideoCapture(0)
    for _ in range(30): cap.read() # Camera warm-up loop
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        print("[ERROR] Camera feed failed. Aborting onboarding registration.")
        return
        
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    face_locs = face_recognition.face_locations(rgb_frame)
    face_encs = face_recognition.face_encodings(rgb_frame, face_locs)
    
    if not face_encs:
        print("[REJECTED] No distinct face detected! Check lighting conditions and rerun.")
        return
        
    print("[SUCCESS] Face landmarks captured and processed successfully.")
    face_profile_list = face_encs[0].tolist() # Converts NumPy array into JSON-friendly format
    
    # 2. Connect to Firebase and push structured node payload
    print("\n[STEP 3] Connecting to Firebase Realtime Database...")
    connect_to_cloud()
    
    db_ref = db.reference(f"/users/{user_id}")
    db_ref.set({
        "pin_hash": get_secure_hash(user_pin),
        "face_encoding": face_profile_list,
        "normal_fp_id": 1,   # Default assigned hardware slot for regular finger matching
        "duress_fp_id": 11,  # Default assigned hardware slot for distress safety alerts
        "mobile": mobile_num
    })
    
    print("\n" + "="*60)
    print(f"🎉 SUCCESS! '{user_id}' is now permanently registered in Firebase!")
    print("="*60)

if __name__ == "__main__":
    run_onboarding()