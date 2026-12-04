/*
 * TriShield Smart Locker — Arduino Uno (Layer 2 trigger + Layer 3 fingerprint,
 * Locks J / K / L). Talks to the PC (server.py -> hardware_bridge.py) over USB
 * serial at 9600 baud.
 *
 *   PC  -> Uno : START | RESET | FACE_VERIFIED | FACE_FAILED      (lines end \r\n)
 *   Uno -> PC  : ACTION:VERIFY_FACE           -> PC opens webcam, checks face
 *                [INFO] Authentication clear. -> PC logs GRANTED
 *                [ALERT] Duress active.       -> PC logs DURESS_ALERT + SMS to emergency
 *                [TRESPASS] <reason>          -> PC logs TRESPASS_ABANDONED + SMS to owner
 *   Any other line the Uno prints is informational only. Do NOT reuse those
 *   exact phrases elsewhere: hardware_bridge.py matches them as substrings.
 *
 * Sequence:
 *   ESP32 PIN OK pulse on D4 -> "ACTION:VERIFY_FACE", wait for the PC's answer
 *   FACE_VERIFIED            -> Lock J opens, wait for a fingerprint
 *   normal finger (slot 1-10)  -> Locks K + L open  -> "[INFO] Authentication clear."
 *   duress finger (slot 11+)   -> Lock K opens only (decoy), L stays sealed
 *                                 -> "[ALERT] Duress active."  (silent SOS by the PC)
 *   3 wrong fingers / timeouts -> everything relocks -> "[TRESPASS] ..."
 * Any reset/failure also pulses D5 so the ESP32 closes Lock I.
 *
 * Maintenance commands (Arduino Serial Monitor, 9600 baud, "Both NL & CR"; close
 * server.py first because only one program can hold the COM port):
 *   ENROLL <id>   enroll a finger into slot <id> (1 = normal, 11 = duress)
 *   DELETE <id>   delete slot <id>
 *   COUNT         number of stored templates
 *   TEST          pretend the ESP32 sent PIN OK (bench test without the ESP32)
 *
 * Libraries: Adafruit Fingerprint Sensor Library, Servo (built in).
 * Board: "Arduino Uno".
 */

#include <Adafruit_Fingerprint.h>
#include <SoftwareSerial.h>
#include <Servo.h>

// ============================== PINS ===============================
const uint8_t FP_RX_PIN     = 2;   // <- R307 TX (green/yellow wire, check your module)
const uint8_t FP_TX_PIN     = 3;   // -> R307 RX (white wire)
const uint8_t PIN_OK_IN     = 4;   // <- ESP32 GPIO17
const uint8_t RELOCK_OUT    = 5;   // -> ESP32 GPIO16 through 1k/2k divider
const uint8_t BUZZER_PIN    = 7;
const uint8_t SERVO_J_PIN   = 9;   // Lock J — face layer
const uint8_t SERVO_K_PIN   = 10;  // Lock K — fingerprint layer
const uint8_t SERVO_L_PIN   = 11;  // Lock L — inner secure vault
const uint8_t STATUS_LED    = 13;

// ============================== CONFIG =============================
const int SERVO_LOCKED_DEG = 0;
const int SERVO_OPEN_DEG   = 90;
const uint8_t DURESS_SLOT_MIN = 11;              // slots >= 11 are duress fingers
const uint8_t MAX_FINGER_TRIES = 3;
const unsigned long FACE_TIMEOUT_MS   = 40000UL; // PC scans 15 s + Firebase lookup
const unsigned long FINGER_TIMEOUT_MS = 30000UL;
const unsigned long OPEN_HOLD_MS      = 30000UL; // auto-relock after granted access

// ============================ GLOBALS ==============================
SoftwareSerial fpSerial(FP_RX_PIN, FP_TX_PIN);
Adafruit_Fingerprint finger(&fpSerial);
Servo lockJ, lockK, lockL;

enum State { IDLE, WAIT_FACE, WAIT_FINGER, OPEN, DURESS };
State state = IDLE;
unsigned long stateSince = 0;
uint8_t fingerTries = 0;
int lastPinOk = LOW;
bool sensorOk = false;

char lineBuf[32];
uint8_t lineLen = 0;

// ============================ HELPERS ==============================
void beep(int ms) {
  digitalWrite(BUZZER_PIN, HIGH);
  delay(ms);
  digitalWrite(BUZZER_PIN, LOW);
}

void setState(State s) {
  state = s;
  stateSince = millis();
}

void pulseRelockToEsp32() {
  digitalWrite(RELOCK_OUT, HIGH);
  delay(500);
  digitalWrite(RELOCK_OUT, LOW);
}

void lockAll() {
  lockJ.write(SERVO_LOCKED_DEG);
  lockK.write(SERVO_LOCKED_DEG);
  lockL.write(SERVO_LOCKED_DEG);
  digitalWrite(STATUS_LED, LOW);
}

void resetSequence(const __FlashStringHelper *why) {
  lockAll();
  pulseRelockToEsp32();
  fingerTries = 0;
  setState(IDLE);
  Serial.print(F("[INFO] Sequence reset: "));
  Serial.println(why);
}

void trespass(const __FlashStringHelper *reason) {
  Serial.print(F("[TRESPASS] "));
  Serial.println(reason);
  beep(800);
  resetSequence(F("trespass"));
}

void startFaceStep() {
  Serial.println(F("[INFO] PIN accepted by ESP32."));
  Serial.println(F("ACTION:VERIFY_FACE"));
  setState(WAIT_FACE);
}

// ======================= FINGERPRINT HELPERS =======================
// Returns matched slot id, 0 if no match, -1 if no finger / not ready.
int scanFinger() {
  uint8_t p = finger.getImage();
  if (p == FINGERPRINT_NOFINGER) return -1;
  if (p != FINGERPRINT_OK) return -1;
  if (finger.image2Tz() != FINGERPRINT_OK) return 0;
  if (finger.fingerFastSearch() != FINGERPRINT_OK) return 0;
  return finger.fingerID;
}

void waitFingerRemoved() {
  unsigned long t0 = millis();
  while (finger.getImage() != FINGERPRINT_NOFINGER && millis() - t0 < 5000) delay(50);
}

bool captureTemplate(uint8_t slot) {
  unsigned long t0 = millis();
  while (finger.getImage() != FINGERPRINT_OK) {
    if (millis() - t0 > 15000) return false;
    delay(50);
  }
  return finger.image2Tz(slot) == FINGERPRINT_OK;
}

void enrollFinger(int id) {
  if (!sensorOk) { Serial.println(F("[ENROLL] Sensor not found.")); return; }
  if (id < 1 || id > 127) { Serial.println(F("[ENROLL] Use an id from 1 to 127.")); return; }
  Serial.print(F("[ENROLL] Slot ")); Serial.print(id);
  Serial.println(id >= DURESS_SLOT_MIN ? F(" (DURESS finger)") : F(" (normal finger)"));
  Serial.println(F("[ENROLL] Place finger..."));
  if (!captureTemplate(1)) { Serial.println(F("[ENROLL] Failed (first scan).")); return; }
  Serial.println(F("[ENROLL] Remove finger."));
  delay(1000);
  waitFingerRemoved();
  Serial.println(F("[ENROLL] Place the same finger again..."));
  if (!captureTemplate(2)) { Serial.println(F("[ENROLL] Failed (second scan).")); return; }
  if (finger.createModel() != FINGERPRINT_OK) { Serial.println(F("[ENROLL] Scans did not match.")); return; }
  if (finger.storeModel(id) != FINGERPRINT_OK) { Serial.println(F("[ENROLL] Could not store.")); return; }
  Serial.println(F("[ENROLL] Stored."));
  beep(100);
}

// ========================== SERIAL INPUT ===========================
void handleCommand(char *cmd) {
  if (strcmp(cmd, "START") == 0) {
    lockAll();
    fingerTries = 0;
    setState(IDLE);
    Serial.println(F("[INFO] Armed. Waiting for PIN on ESP32 keypad."));
  } else if (strcmp(cmd, "RESET") == 0) {
    resetSequence(F("dashboard reset"));
  } else if (strcmp(cmd, "FACE_VERIFIED") == 0) {
    if (state != WAIT_FACE) return;
    lockJ.write(SERVO_OPEN_DEG);
    beep(80);
    fingerTries = 0;
    setState(WAIT_FINGER);
    Serial.println(F("[INFO] Face verified. Lock J open. Place finger."));
  } else if (strcmp(cmd, "FACE_FAILED") == 0) {
    if (state != WAIT_FACE) return;
    // The PC already logged REJECTED_FACE_FAILURE and alerted the owner,
    // so no [TRESPASS] line here (it would log + SMS a second time).
    beep(600);
    resetSequence(F("face failed"));
  } else if (strncmp(cmd, "ENROLL ", 7) == 0) {
    enrollFinger(atoi(cmd + 7));
  } else if (strncmp(cmd, "DELETE ", 7) == 0) {
    int id = atoi(cmd + 7);
    Serial.println(finger.deleteModel(id) == FINGERPRINT_OK ? F("[ENROLL] Deleted.") : F("[ENROLL] Delete failed."));
  } else if (strcmp(cmd, "COUNT") == 0) {
    finger.getTemplateCount();
    Serial.print(F("[ENROLL] Templates stored: "));
    Serial.println(finger.templateCount);
  } else if (strcmp(cmd, "TEST") == 0) {
    if (state == IDLE) startFaceStep();
  }
}

void readSerialLines() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r' || c == '\n') {
      if (lineLen) {
        lineBuf[lineLen] = '\0';
        handleCommand(lineBuf);
        lineLen = 0;
      }
    } else if (lineLen < sizeof(lineBuf) - 1) {
      lineBuf[lineLen++] = c;
    }
  }
}

// ============================== SETUP ==============================
void setup() {
  Serial.begin(9600);
  pinMode(PIN_OK_IN, INPUT);      // driven by ESP32; add 10k pull-down if left floating
  pinMode(RELOCK_OUT, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(STATUS_LED, OUTPUT);

  lockJ.attach(SERVO_J_PIN);
  lockK.attach(SERVO_K_PIN);
  lockL.attach(SERVO_L_PIN);
  lockAll();

  finger.begin(57600);            // R307 default baud
  sensorOk = finger.verifyPassword();
  Serial.println(sensorOk ? F("[INFO] R307 fingerprint sensor ready.")
                          : F("[INFO] R307 not found - check wiring."));
  setState(IDLE);
}

// =============================== LOOP ==============================
void loop() {
  readSerialLines();
  unsigned long now = millis();

  // Rising edge from the ESP32 = PIN verified by the backend.
  int pinOk = digitalRead(PIN_OK_IN);
  if (pinOk == HIGH && lastPinOk == LOW && state == IDLE) startFaceStep();
  lastPinOk = pinOk;

  switch (state) {
    case IDLE:
      break;

    case WAIT_FACE:
      if (now - stateSince > FACE_TIMEOUT_MS) trespass(F("No face result from PC (timeout)."));
      break;

    case WAIT_FINGER: {
      if (now - stateSince > FINGER_TIMEOUT_MS) {
        trespass(F("Fingerprint step abandoned (timeout)."));
        break;
      }
      int id = scanFinger();
      if (id < 0) break;               // no finger on sensor
      if (id == 0) {
        fingerTries++;
        beep(300);
        Serial.print(F("[INFO] Finger not recognised ("));
        Serial.print(fingerTries); Serial.print('/'); Serial.print(MAX_FINGER_TRIES);
        Serial.println(')');
        waitFingerRemoved();
        if (fingerTries >= MAX_FINGER_TRIES) trespass(F("Fingerprint failed 3 times."));
      } else if (id >= DURESS_SLOT_MIN) {
        lockK.write(SERVO_OPEN_DEG);   // decoy compartment only; Lock L stays sealed
        Serial.println(F("[ALERT] Duress active."));
        setState(DURESS);
      } else {
        lockK.write(SERVO_OPEN_DEG);
        lockL.write(SERVO_OPEN_DEG);
        digitalWrite(STATUS_LED, HIGH);
        beep(80); delay(80); beep(80);
        Serial.println(F("[INFO] Authentication clear."));
        setState(OPEN);
      }
      break;
    }

    case OPEN:
      if (now - stateSince > OPEN_HOLD_MS) resetSequence(F("auto relock"));
      break;

    case DURESS:
      // Behave like a normal unlock to the person forcing entry; stays until
      // RESET from the dashboard.
      break;
  }
}
