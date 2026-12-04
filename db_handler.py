import firebase_admin
from firebase_admin import credentials, db
import hashlib
import datetime

# =========================================================================
# CONFIGURATION
# =========================================================================
from settings import FIREBASE_KEY_FILE as SERVICE_ACCOUNT_PATH, FIREBASE_DATABASE_URL as DATABASE_URL

def init_firebase():
    if not firebase_admin._apps:
        cred = credentials.Certificate(SERVICE_ACCOUNT_PATH)
        firebase_admin.initialize_app(cred, {"databaseURL": DATABASE_URL})

def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()

def register_user_to_db(user_id, pin, face_encoding, normal_fp_id, duress_fp_id, mobile="", emergency=""):
    init_firebase()
    ref = db.reference(f"/users/{user_id}")
    ref.set({
        "pin_hash": hash_pin(pin),
        "face_encoding": face_encoding,     # Stored as a 128-d list array
        "normal_fp_id": int(normal_fp_id),   # Maps to Arduino Flash ID Slot (e.g., 1)
        "duress_fp_id": int(duress_fp_id),   # Maps to Arduino Flash ID Slot (e.g., 11)
        "mobile": mobile,
        "emergency_contact": emergency
    })
    print(f"[FIREBASE] User profile '{user_id}' safely registered online.")

def get_user_profile(user_id):
    init_firebase()
    return db.reference(f"/users/{user_id}").get()

def verify_user_pin(user_id, entered_pin) -> bool:
    user = get_user_profile(user_id)
    if not user:
        return False
    return user.get("pin_hash") == hash_pin(entered_pin)

def log_access_attempt(user_id, pin_passed, face_passed, fp_passed, duress, status):
    init_firebase()
    db.reference("/access_log").push({
        "user_id": user_id,
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "pin_passed": bool(pin_passed),
        "face_passed": bool(face_passed),
        "fingerprint_passed": bool(fp_passed),
        "duress": bool(duress),
        "status": status  # "GRANTED", "REJECTED", "DURESS_ALERT"
    })
    print("[FIREBASE] Central security access event logs pushed.")

def get_audit_log(limit: int = 200):
    """
    Fetch the historical access log and return it as a plain list of dicts,
    newest first, matching the TriShield audit table schema:
    timestamp, user_id, pin_passed, face_passed, fingerprint_passed, duress, status.

    NOTE: We sort client-side instead of using order_by_child('timestamp')
    because the Firebase Realtime Database rules do not define an indexOn
    for /access_log. Adding .indexOn: "timestamp" in the Firebase console
    would let us push the sort/limit to the server.
    """
    init_firebase()
    raw = db.reference("/access_log").get() or {}
    rows = list(raw.values())
    rows.sort(key=lambda row: row.get("timestamp", ""), reverse=True)
    return rows[:limit]

def update_user_credentials(user_id, pin, mobile="", emergency="", normal_fp_id=None, duress_fp_id=None):
    """
    Merge-update a user's PIN/contact/fingerprint-slot fields via the
    '/register' dashboard endpoint. Uses .update() (not .set()) so an
    existing 'face_encoding' captured separately via onboard_user.py is
    never overwritten.
    """
    init_firebase()
    payload = {
        "pin_hash": hash_pin(pin),
        "mobile": mobile,
        "emergency_contact": emergency,
    }
    if normal_fp_id not in (None, ""):
        payload["normal_fp_id"] = int(normal_fp_id)
    if duress_fp_id not in (None, ""):
        payload["duress_fp_id"] = int(duress_fp_id)

    db.reference(f"/users/{user_id}").update(payload)
    print(f"[FIREBASE] User credentials for '{user_id}' updated.")