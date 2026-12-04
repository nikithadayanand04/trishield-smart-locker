"""
Temporary harness to run server.py with mocked hardware/Firebase so we can
open a real browser and click through the TriShield dashboard without physical
hardware attached. Deleted after QA.
"""
import os
import sys
import types

# Mock mode never sends real SMS: blank Twilio settings before settings.py reads .env
for _k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_NUMBER"):
    os.environ[_k] = ""
from unittest.mock import MagicMock

# ---- Mock pyserial ----
fake_serial = types.ModuleType("serial")


class FakeSerial:
    def __init__(self, *args, **kwargs):
        self._buffer = b""
        self.in_waiting = 0

    def write(self, data):
        self._buffer += data
        return len(data)

    def flush(self):
        pass

    def readline(self):
        line, self._buffer = self._buffer.split(b"\n", 1) if b"\n" in self._buffer else (self._buffer, b"")
        return line + b"\n"


fake_serial.Serial = FakeSerial
sys.modules["serial"] = fake_serial

# ---- Mock cv2 / face_recognition ----
sys.modules["cv2"] = MagicMock()
sys.modules["face_recognition"] = MagicMock()

# ---- Mock firebase_admin / db ----
fake_firebase_admin = types.ModuleType("firebase_admin")
fake_firebase_admin._apps = ["dummy"]
fake_firebase_admin.credentials = MagicMock()
fake_firebase_admin.initialize_app = lambda *a, **k: None

fake_db = MagicMock()
users = {
    "user_01": {
        "pin_hash": "03ac674216f3e15c761ee1a5e255f067953623c8b388b4459e13f978d7c846f4",  # 1234
        "face_encoding": [0.0] * 128,
        "normal_fp_id": 1,
        "duress_fp_id": 11,
    }
}
access_log = {}


def make_ref(path):
    ref = MagicMock()
    if path == "/access_log":
        ref.get.return_value = access_log
        ref.push.side_effect = lambda v: access_log.update({f"k{len(access_log)}": v})
    elif path.startswith("/users/"):
        uid = path.split("/")[-1]
        ref.get.return_value = users.get(uid)
        def update_user(v):
            users.setdefault(uid, {}).update(v)
        ref.update.side_effect = update_user
        def set_user(v):
            users[uid] = v
        ref.set.side_effect = set_user
    else:
        ref.get.return_value = None
    ref.order_by_child.return_value = ref
    ref.limit_to_last.return_value = ref
    ref.update.return_value = None
    return ref


fake_db.reference.side_effect = make_ref
fake_firebase_admin.db = fake_db

sys.modules["firebase_admin"] = fake_firebase_admin
sys.modules["firebase_admin.credentials"] = fake_firebase_admin.credentials
sys.modules["firebase_admin.db"] = fake_db

# ---- Import and start server ----
import server  # noqa: E402

server.hardware_bridge.init(server.socketio)
import os
PORT = int(os.environ.get("PORT", "5000"))
print(f"[TEST SERVER] Running on http://localhost:{PORT}")
server.socketio.run(server.app, host="0.0.0.0", port=PORT, allow_unsafe_werkzeug=True)
