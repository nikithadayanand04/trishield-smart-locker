# TriShield — 3-Layer IoT Smart Locker

A smart locker that opens only after **three** checks pass in order:

| Layer | Check | Hardware | Lock opened |
|---|---|---|---|
| 1 | User number + PIN on keypad, verified against Firebase | ESP32 + 4x4 keypad + 16x2 I2C LCD | **Lock I** |
| 2 | Face recognition on the PC webcam (`face_recognition`, 128-d encoding in Firebase) | PC webcam, triggered by the Uno | **Lock J** |
| 3 | Fingerprint | Arduino Uno + R307 sensor | **Locks K + L** |

Security features:

- **Duress finger**: a second enrolled finger (slot 11+) opens only the decoy compartment (Lock K), keeps the vault (Lock L) sealed, and silently texts the emergency contact.
- **Trespass alerts** by SMS (Twilio) to the owner for a wrong PIN, a face mismatch, or an abandoned or failed fingerprint step.
- Every attempt is logged to Firebase (`/access_log`) and shown live on a web dashboard (React + Socket.IO).

![System overview](docs/wiring/system_overview.png)

---

## Repository layout

```
server.py              Flask + Socket.IO backend, serves the dashboard (port 5000)
hardware_bridge.py     Serial link to the Uno, ESP32 PIN endpoint (port 8080), face check, SMS
db_handler.py          Firebase Realtime Database: users, PIN hashes, audit log
settings.py            All configuration, read from environment variables / .env
onboard_user.py        Registers a user: ID, PIN, mobile and face encoding into Firebase
.tmp_run_server_with_mocks.py   Runs the whole backend with fake hardware and Firebase (demo / testing)
dashboard/             React + Vite dashboard source; dashboard/dist is the built copy that server.py serves
static/                Older plain-JS dashboard (used only if dashboard/dist is missing)
firmware/
  esp32_keypad_lock1/          ESP32 sketch: keypad, LCD, Lock I, Wi-Fi PIN check
  uno_face_fingerprint_locks/  Uno sketch: face trigger, R307 fingerprint, Locks J/K/L
docs/wiring/           Wiring diagrams (PNG + SVG)
camera_bridge.py       Older standalone version of hardware_bridge.py (no dashboard)
app.py                 Separate Streamlit demo dashboard with generated data (optional)
```

---

## Parts list

| Qty | Part |
|---|---|
| 1 | ESP32 DevKit (38-pin, "ESP32 Dev Module") |
| 1 | Arduino Uno + USB cable |
| 1 | R307 (or R305/AS608) optical fingerprint sensor |
| 1 | 4x4 membrane keypad |
| 1 | 16x2 LCD with I2C backpack (PCF8574, address 0x27 or 0x3F) |
| 4 | Servo motors (SG90 for a model, MG996R for real latches): Locks I, J, K, L |
| 2 | Active buzzers (optional) |
| 1 | 5 V / 2 A (or higher) external supply for the servos |
| 1 each | 1 kΩ and 2 kΩ resistors (voltage divider), 10 kΩ (optional pull-down) |
| 1 | PC or laptop with a webcam (runs the backend and the face check) |

---

## Wiring

### ESP32
![ESP32 wiring](docs/wiring/esp32_wiring.png)

| ESP32 | Connects to |
|---|---|
| GPIO13, 14, 27, 26 | Keypad R1, R2, R3, R4 |
| GPIO25, 33, 32, 19 | Keypad C1, C2, C3, C4 |
| GPIO21 / GPIO22 | LCD SDA / SCL |
| VIN (5 V) / GND | LCD VCC / GND |
| GPIO18 | Lock I servo signal |
| GPIO4 | Buzzer + |
| GPIO17 | Uno D4 (PIN OK signal) |
| GPIO16 | Divider mid-point (RELOCK signal from Uno D5) |
| GND | Uno GND and servo supply GND (common ground) |

### Arduino Uno
![Uno wiring](docs/wiring/uno_wiring.png)

| Uno | Connects to |
|---|---|
| 5V / GND | R307 VCC / GND |
| D2 | R307 TX |
| D3 | R307 RX |
| D9 / D10 / D11 | Lock J / Lock K / Lock L servo signals |
| D7 | Buzzer + |
| D4 | ESP32 GPIO17 (optional 10 kΩ pull-down to GND) |
| D5 | 1 kΩ → mid-point → ESP32 GPIO16; mid-point → 2 kΩ → GND |
| USB | PC running `server.py` |

> **Important:** never connect Uno D5 straight to the ESP32. ESP32 pins are 3.3 V only, so the 1 kΩ/2 kΩ divider brings the Uno's 5 V down to about 3.3 V.
> Power the servos from the external 5 V supply, not from the boards, and join all grounds.

### Board-to-board signals

| Signal | Direction | Meaning |
|---|---|---|
| PIN OK (GPIO17 → D4) | ESP32 → Uno | 300 ms HIGH pulse after the backend accepts the PIN |
| RELOCK (D5 → GPIO16) | Uno → ESP32 | 500 ms HIGH pulse: the sequence was reset or failed, so close Lock I |

### PC ↔ Uno serial protocol (9600 baud, lines end `\r\n`)

| Direction | Line | Effect |
|---|---|---|
| PC → Uno | `START` | Arm a new attempt (dashboard **Start Access**) |
| PC → Uno | `RESET` | Close every lock (dashboard **Reset**) |
| PC → Uno | `FACE_VERIFIED` / `FACE_FAILED` | Result of the webcam check |
| Uno → PC | `ACTION:VERIFY_FACE` | PIN passed: PC opens the webcam |
| Uno → PC | `[INFO] Authentication clear.` | Normal finger: logged as GRANTED |
| Uno → PC | `[ALERT] Duress active.` | Duress finger: DURESS_ALERT + SMS to emergency contact |
| Uno → PC | `[TRESPASS] <reason>` | Timeout or 3 wrong fingers: TRESPASS_ABANDONED + SMS to owner |

The ESP32 calls the PC over Wi-Fi: `POST http://<PC-IP>:8080/verify_pin` with `{"user_id":"user_01","pin":"1234"}`. The PC answers `200` (correct) or `401` (wrong).

---

## Setup procedure

### 1. Firebase
1. Create a Firebase project and add a **Realtime Database**.
2. Project settings → Service accounts → **Generate new private key**. Save the JSON file in this folder.
3. `cp .env.example .env`, then set `FIREBASE_KEY_FILE` (the JSON file name) and `FIREBASE_DATABASE_URL`.

### 2. Twilio (optional, for SMS alerts)
Put `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_NUMBER`, `OWNER_NUMBER` and `EMERGENCY_NUMBER` in `.env`. If you leave them blank, alerts are only printed in the console.

### 3. Python backend
Python 3.10 – 3.12.
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```
`face-recognition` needs **dlib**, which needs CMake and a C++ compiler: on Windows, Visual Studio Build Tools; on macOS, `xcode-select --install` and `brew install cmake`.

### 4. Flash the firmware (Arduino IDE)
Install these libraries from Library Manager: **Keypad** (Mark Stanley), **LiquidCrystal I2C** (Frank de Brabander), **ESP32Servo**, **Adafruit Fingerprint Sensor Library**. Install the **esp32** boards package by Espressif.

1. **ESP32**: open `firmware/esp32_keypad_lock1/esp32_keypad_lock1.ino`. Set `WIFI_SSID`, `WIFI_PASSWORD` and `SERVER_IP` (the PC's local IP from `ipconfig` or `ifconfig`; the PC and ESP32 must be on the same Wi-Fi). Board: *ESP32 Dev Module*. Upload.
2. **Uno**: open `firmware/uno_face_fingerprint_locks/uno_face_fingerprint_locks.ino`. Board: *Arduino Uno*. Upload.
3. Note the Uno's port and set `ARDUINO_PORT` in `.env` (for example `COM3`, or `/dev/cu.usbmodem1101` on macOS).

### 5. Enroll fingerprints
With `server.py` **not** running, open the Arduino Serial Monitor on the Uno (9600 baud, "Both NL & CR") and type:
```
ENROLL 1      ← the owner's normal finger
ENROLL 11     ← a different finger, used as the duress finger
COUNT         ← check that both are stored
```
Slots 1–10 count as normal fingers and slots 11 and up as duress fingers. `DELETE <id>` removes one.

### 6. Register the user (PIN + face)
```bash
python onboard_user.py
```
Enter the user ID as `user_01` (the keypad's user number 1 maps to `user_01`, 2 to `user_02`, and so on), a PIN of 4–8 digits, and a mobile number, then look at the webcam. You can also update the PIN and contacts later from the dashboard's register form.

### 7. Run
```bash
python server.py
```
Open <http://localhost:5000>. On Windows, allow Python through the firewall so the ESP32 can reach port 8080.

---

## How to use it

1. (Optional) Press **Start Access** on the dashboard.
2. On the keypad, enter the **user number**, press `#`, then the **PIN**, then `#`. `*` clears or goes back; `A` relocks Lock I.
3. If the PIN is correct, Lock I opens and the webcam window appears. Look at the camera (15 s).
4. If the face matches, Lock J opens. Place your finger on the sensor (30 s, 3 tries).
5. With the normal finger, Locks K and L open and the attempt is logged as GRANTED. Everything relocks after 30 s or when you press **Reset**.
6. With the duress finger, only Lock K opens, Lock L stays sealed and the emergency contact gets an SMS.

Any failure relocks every lock, logs the attempt, and texts the owner.

| Event | Logged status | SMS |
|---|---|---|
| Wrong PIN | REJECTED_INVALID_PIN | owner |
| Face mismatch | REJECTED_FACE_FAILURE | owner |
| Fingerprint timeout / 3 wrong fingers / no face result | TRESPASS_ABANDONED | owner |
| Duress finger | DURESS_ALERT | emergency contact |
| Full success | GRANTED | – |

The ESP32 also locks the keypad for 30 s after 3 wrong PINs.

---

## Demo without hardware

```bash
pip install Flask flask-socketio numpy requests
python .tmp_run_server_with_mocks.py      # PORT=5050 to change the port
```
This fakes the Arduino, the webcam and Firebase (test user `user_01`, PIN `1234`) and never sends SMS, so you can click through the dashboard at <http://localhost:5000>. On macOS, port 5000 is often taken by AirPlay Receiver, so use `PORT=5050`.

## Rebuilding the dashboard
```bash
cd dashboard && npm install && npm run build   # outputs dashboard/dist, served by server.py
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Serial connection failure on COM3` | Wrong `ARDUINO_PORT`, or the Serial Monitor still has the port open |
| LCD lights up but shows no text | Turn the contrast potentiometer on the backpack; try `LCD_ADDR 0x3F` |
| ESP32 shows "Server offline" | Wrong `SERVER_IP`, PC firewall blocking port 8080, or the boards are on different networks |
| "R307 not found" on the Uno | TX/RX swapped (sensor TX → D2) or no 5 V |
| Servos jitter or boards reset | Servos are powered from the board; use the external 5 V supply with a common GND |
| Face never matches | Re-run `onboard_user.py` in the same lighting; raise `FACE_TOLERANCE` slightly (for example 0.6) |
