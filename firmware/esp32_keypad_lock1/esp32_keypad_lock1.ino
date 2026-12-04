/*
 * TriShield Smart Locker — ESP32 (Layer 1: User ID + PIN keypad, Lock I)
 *
 * Flow:
 *   1. LCD asks for a user number (e.g. "1" -> user_01), confirmed with '#'.
 *   2. LCD asks for the PIN, confirmed with '#'.
 *   3. POSTs {"user_id": "...", "pin": "..."} to the PC backend at
 *      http://<SERVER_IP>:8080/verify_pin  (hardware_bridge.py / ESP32RequestHandler).
 *        200 -> PIN OK: opens Lock I and pulses PIN_OK_OUT so the Uno starts face ID.
 *        401 -> wrong PIN: the backend logs it and SMSes the owner.
 *   4. Lock I closes again when the Uno raises RELOCK (sequence reset/failed),
 *      or after LOCK1_MAX_OPEN_MS as a safety net.
 *
 * Keys:  0-9 digits   '#' confirm   '*' clear / go back   'A' relock now
 *
 * Libraries (Arduino IDE > Library Manager): Keypad (Mark Stanley),
 * LiquidCrystal_I2C (Frank de Brabander), ESP32Servo (Kevin Harrington).
 * Board: "ESP32 Dev Module".
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <Keypad.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <ESP32Servo.h>

// ============================== CONFIG ==============================
const char *WIFI_SSID     = "YOUR_WIFI_NAME";
const char *WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char *SERVER_IP     = "192.168.1.100";   // IP of the PC running server.py
const int   SERVER_PORT   = 8080;              // ESP32_HTTP_PORT in hardware_bridge.py

const int  LCD_ADDR = 0x27;                    // try 0x3F if the LCD stays blank
const int  SERVO_LOCKED_DEG = 0;
const int  SERVO_OPEN_DEG   = 90;

const uint8_t MAX_WRONG_PINS          = 3;       // then keypad lockout
const unsigned long LOCKOUT_MS        = 30000;
const unsigned long LOCK1_MAX_OPEN_MS = 120000;  // safety auto-relock
const unsigned long ENTRY_IDLE_MS     = 20000;   // clear half-typed input

// ============================== PINS ===============================
// 4x4 membrane keypad (avoids strapping pins 0, 2, 5, 12, 15)
byte ROW_PINS[4] = {13, 14, 27, 26};
byte COL_PINS[4] = {25, 33, 32, 19};
// LCD I2C: SDA = GPIO21, SCL = GPIO22 (ESP32 defaults)
const int SERVO_LOCK1_PIN = 18;
const int PIN_OK_OUT      = 17;   // -> Uno D4 (3.3 V HIGH is read as HIGH by the Uno)
const int RELOCK_IN       = 16;   // <- Uno D5 through a 1k/2k voltage divider (5 V -> 3.3 V)
const int BUZZER_PIN      = 4;    // optional active buzzer

// ============================ GLOBALS ==============================
char KEYS[4][4] = {
  {'1', '2', '3', 'A'},
  {'4', '5', '6', 'B'},
  {'7', '8', '9', 'C'},
  {'*', '0', '#', 'D'},
};
Keypad keypad = Keypad(makeKeymap(KEYS), ROW_PINS, COL_PINS, 4, 4);
LiquidCrystal_I2C lcd(LCD_ADDR, 16, 2);
Servo lock1;

enum State { ENTER_USER, ENTER_PIN, LOCK1_OPEN, LOCKED_OUT };
State state = ENTER_USER;

String userInput;
String pinInput;
uint8_t wrongPins = 0;
unsigned long stateSince = 0;
unsigned long lastKeyAt = 0;

// ============================ HELPERS ==============================
void beep(int ms) {
  digitalWrite(BUZZER_PIN, HIGH);
  delay(ms);
  digitalWrite(BUZZER_PIN, LOW);
}

void show(const String &l1, const String &l2 = "") {
  lcd.clear();
  lcd.setCursor(0, 0); lcd.print(l1.substring(0, 16));
  lcd.setCursor(0, 1); lcd.print(l2.substring(0, 16));
}

String userIdFromNumber(const String &n) {
  // "1" -> "user_01", "12" -> "user_12" (register users with IDs in this format)
  char buf[16];
  snprintf(buf, sizeof(buf), "user_%02d", (int)n.toInt());
  return String(buf);
}

void goEnterUser() {
  state = ENTER_USER;
  userInput = "";
  pinInput = "";
  stateSince = millis();
  show("TriShield Locker", "User No:");
}

void goEnterPin() {
  state = ENTER_PIN;
  pinInput = "";
  stateSince = millis();
  show(userIdFromNumber(userInput), "PIN:");
}

void relockLock1(const char *why) {
  lock1.write(SERVO_LOCKED_DEG);
  Serial.printf("[LOCK I] Closed (%s)\n", why);
  goEnterUser();
}

void ensureWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  show("Connecting WiFi", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) delay(250);
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("[WIFI] Connected, IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("[WIFI] Connection failed");
  }
}

// Returns HTTP status code (200 ok, 401 wrong), or <= 0 on network error.
int verifyPinWithServer(const String &userId, const String &pin) {
  ensureWifi();
  if (WiFi.status() != WL_CONNECTED) return -1;

  HTTPClient http;
  String url = String("http://") + SERVER_IP + ":" + SERVER_PORT + "/verify_pin";
  http.begin(url);
  http.setTimeout(8000);   // backend reads Firebase before answering
  http.addHeader("Content-Type", "application/json");
  String body = "{\"user_id\":\"" + userId + "\",\"pin\":\"" + pin + "\"}";
  int code = http.POST(body);
  Serial.printf("[HTTP] POST %s -> %d\n", url.c_str(), code);
  http.end();
  return code;
}

void submitPin() {
  String userId = userIdFromNumber(userInput);
  show("Verifying...", userId);
  int code = verifyPinWithServer(userId, pinInput);

  if (code == 200) {
    wrongPins = 0;
    lock1.write(SERVO_OPEN_DEG);
    digitalWrite(PIN_OK_OUT, HIGH);   // Uno latches the rising edge
    delay(300);
    digitalWrite(PIN_OK_OUT, LOW);
    beep(80);
    state = LOCK1_OPEN;
    stateSince = millis();
    show("PIN OK - Lock I", "Look at camera");
    Serial.println("[LOCK I] Open - face verification handed to Uno/PC");
  } else if (code == 401) {
    wrongPins++;
    beep(400);
    Serial.printf("[PIN] Wrong PIN (%u/%u)\n", wrongPins, MAX_WRONG_PINS);
    if (wrongPins >= MAX_WRONG_PINS) {
      state = LOCKED_OUT;
      stateSince = millis();
      show("Too many tries", "Locked 30s");
    } else {
      show("Wrong PIN", String(MAX_WRONG_PINS - wrongPins) + " tries left");
      delay(1500);
      goEnterUser();
    }
  } else {
    show("Server offline", "Check PC / WiFi");
    delay(2000);
    goEnterUser();
  }
}

// ============================== SETUP ==============================
void setup() {
  Serial.begin(115200);
  pinMode(PIN_OK_OUT, OUTPUT);
  digitalWrite(PIN_OK_OUT, LOW);
  pinMode(RELOCK_IN, INPUT_PULLDOWN);
  pinMode(BUZZER_PIN, OUTPUT);

  Wire.begin(21, 22);
  lcd.init();
  lcd.backlight();

  lock1.setPeriodHertz(50);
  lock1.attach(SERVO_LOCK1_PIN, 500, 2400);
  lock1.write(SERVO_LOCKED_DEG);

  ensureWifi();
  goEnterUser();
}

// =============================== LOOP ==============================
void loop() {
  unsigned long now = millis();

  // Uno asks us to relock (face failed, trespass, reset, or locker relocked).
  if (state == LOCK1_OPEN && digitalRead(RELOCK_IN) == HIGH) {
    relockLock1("Uno relock signal");
    return;
  }

  if (state == LOCK1_OPEN && now - stateSince > LOCK1_MAX_OPEN_MS) {
    relockLock1("safety timeout");
    return;
  }

  if (state == LOCKED_OUT) {
    if (now - stateSince > LOCKOUT_MS) {
      wrongPins = 0;
      goEnterUser();
    }
    return;
  }

  if ((state == ENTER_USER || state == ENTER_PIN) &&
      (userInput.length() || pinInput.length()) && now - lastKeyAt > ENTRY_IDLE_MS) {
    goEnterUser();
  }

  char key = keypad.getKey();
  if (!key) return;
  lastKeyAt = now;
  beep(20);

  if (state == LOCK1_OPEN) {
    if (key == 'A') relockLock1("manual");
    return;
  }

  if (state == ENTER_USER) {
    if (isDigit(key) && userInput.length() < 2) {
      userInput += key;
      show("TriShield Locker", "User No: " + userInput);
    } else if (key == '*') {
      goEnterUser();
    } else if (key == '#' && userInput.length() > 0) {
      goEnterPin();
    }
  } else if (state == ENTER_PIN) {
    if (isDigit(key) && pinInput.length() < 8) {
      pinInput += key;
      String stars;
      for (unsigned i = 0; i < pinInput.length(); i++) stars += '*';
      show(userIdFromNumber(userInput), "PIN: " + stars);
    } else if (key == '*') {
      if (pinInput.length()) goEnterPin(); else goEnterUser();
    } else if (key == '#' && pinInput.length() >= 4) {
      submitPin();
    }
  }
}
