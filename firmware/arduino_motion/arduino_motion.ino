/*
 * ============================================================================
 * AI Humanoid Robot V2 - Arduino UNO R3 Servo Motion Controller
 * ============================================================================
 * Controls 4 SG90 / MG90S / MG996R servo motors via non-blocking millis() state
 * machine without interrupting ESP32 audio streaming.
 *
 * UART Wiring (via SoftwareSerial so USB Serial remains free for debugging):
 *   UNO Pin 2 (RX) <-- ESP32 GPIO 17 (TX2, 3.3V is valid HIGH for UNO)
 *   UNO Pin 3 (TX) --> 1k/2k Voltage Divider --> ESP32 GPIO 16 (RX2, 3.3V max!)
 *   GND            <-- Common GND with ESP32 & Servo 5V External PSU
 *
 * Supported Commands (newline-terminated):
 *   EYE_LEFT, EYE_RIGHT, EYE_UP, EYE_DOWN,
 *   HEAD_LEFT, HEAD_RIGHT, HEAD_NOD, HEAD_SHAKE,
 *   SPEAK_START, SPEAK_STOP, IDLE
 * ============================================================================
 */

#include <Arduino.h>
#include <Servo.h>
#include <SoftwareSerial.h>

// UART Pins to ESP32
#define ESP_RX_PIN 2
#define ESP_TX_PIN 3
#define ESP_BAUD   9600

// Servo Signal Pins
#define PIN_EYE_LR 9
#define PIN_EYE_UD 10
#define PIN_MOUTH  6
#define PIN_HEAD   5

// Safe Mechanical Angle Limits (Adjust carefully to match your linkage!)
#define EYE_LR_MIN     60
#define EYE_LR_CENTER  90
#define EYE_LR_MAX     120

#define EYE_UD_MIN     65
#define EYE_UD_CENTER  90
#define EYE_UD_MAX     115

#define MOUTH_CLOSED   85
#define MOUTH_OPEN     125

#define HEAD_MIN       45
#define HEAD_CENTER    90
#define HEAD_MAX       135

Servo eyeLRServo;
Servo eyeUDServo;
Servo mouthServo;
Servo headServo;
SoftwareSerial espSerial(ESP_RX_PIN, ESP_TX_PIN);

// Current & Target Positions for smooth non-blocking stepping
int curEyeLR = EYE_LR_CENTER, tgtEyeLR = EYE_LR_CENTER;
int curEyeUD = EYE_UD_CENTER, tgtEyeUD = EYE_UD_CENTER;
int curMouth = MOUTH_CLOSED,  tgtMouth = MOUTH_CLOSED;
int curHead  = HEAD_CENTER,   tgtHead  = HEAD_CENTER;

enum MotionMode {
  MODE_IDLE,
  MODE_SPEAKING,
  MODE_NODDING,
  MODE_SHAKING
};

MotionMode motionMode = MODE_IDLE;
unsigned long lastServoTickMs = 0;
unsigned long lastAnimTickMs = 0;
unsigned long lastBlinkOrGlanceMs = 0;
uint8_t animPhase = 0;
String rxBuffer = "";

int clampAngle(int val, int minA, int maxA) {
  if (val < minA) return minA;
  if (val > maxA) return maxA;
  return val;
}

int stepToward(int current, int target, int stepSize) {
  if (current < target) return min(current + stepSize, target);
  if (current > target) return max(current - stepSize, target);
  return current;
}

void applyCommand(String cmd) {
  cmd.trim();
  cmd.toUpperCase();
  if (cmd.length() == 0) return;

  Serial.print("[CMD] ");
  Serial.println(cmd);

  if (cmd == "EYE_LEFT") {
    tgtEyeLR = EYE_LR_MIN;
  } else if (cmd == "EYE_RIGHT") {
    tgtEyeLR = EYE_LR_MAX;
  } else if (cmd == "EYE_UP") {
    tgtEyeUD = EYE_UD_MAX;
  } else if (cmd == "EYE_DOWN") {
    tgtEyeUD = EYE_UD_MIN;
  } else if (cmd == "HEAD_LEFT") {
    motionMode = MODE_IDLE;
    tgtHead = HEAD_MIN;
  } else if (cmd == "HEAD_RIGHT") {
    motionMode = MODE_IDLE;
    tgtHead = HEAD_MAX;
  } else if (cmd == "HEAD_NOD") {
    motionMode = MODE_NODDING;
    animPhase = 0;
    lastAnimTickMs = millis();
  } else if (cmd == "HEAD_SHAKE") {
    motionMode = MODE_SHAKING;
    animPhase = 0;
    lastAnimTickMs = millis();
  } else if (cmd == "SPEAK_START") {
    motionMode = MODE_SPEAKING;
    animPhase = 0;
    lastAnimTickMs = millis();
  } else if (cmd == "SPEAK_STOP") {
    motionMode = MODE_IDLE;
    tgtMouth = MOUTH_CLOSED;
  } else if (cmd == "IDLE") {
    motionMode = MODE_IDLE;
    tgtEyeLR = EYE_LR_CENTER;
    tgtEyeUD = EYE_UD_CENTER;
    tgtMouth = MOUTH_CLOSED;
    tgtHead  = HEAD_CENTER;
  } else {
    espSerial.println("ERR:UNKNOWN_CMD");
    return;
  }

  espSerial.print("ACK:");
  espSerial.println(cmd);
}

void updateAnimations(unsigned long now) {
  if (motionMode == MODE_SPEAKING) {
    // Non-blocking jaw animation synchronized to speech cadence
    if (now - lastAnimTickMs >= 160) {
      lastAnimTickMs = now;
      animPhase = (animPhase + 1) % 4;
      if (animPhase == 0) tgtMouth = MOUTH_OPEN;
      else if (animPhase == 1) tgtMouth = MOUTH_CLOSED + 12;
      else if (animPhase == 2) tgtMouth = MOUTH_OPEN - 6;
      else tgtMouth = MOUTH_CLOSED;
    }
  } else if (motionMode == MODE_NODDING) {
    // Subtle eye up/down nod sequence
    if (now - lastAnimTickMs >= 220) {
      lastAnimTickMs = now;
      animPhase++;
      if (animPhase == 1) tgtEyeUD = EYE_UD_MIN;
      else if (animPhase == 2) tgtEyeUD = EYE_UD_MAX;
      else if (animPhase == 3) tgtEyeUD = EYE_UD_MIN;
      else {
        tgtEyeUD = EYE_UD_CENTER;
        motionMode = MODE_IDLE;
      }
    }
  } else if (motionMode == MODE_SHAKING) {
    if (now - lastAnimTickMs >= 260) {
      lastAnimTickMs = now;
      animPhase++;
      if (animPhase == 1) tgtHead = HEAD_CENTER - 20;
      else if (animPhase == 2) tgtHead = HEAD_CENTER + 20;
      else if (animPhase == 3) tgtHead = HEAD_CENTER - 15;
      else {
        tgtHead = HEAD_CENTER;
        motionMode = MODE_IDLE;
      }
    }
  } else if (motionMode == MODE_IDLE) {
    // Gentle lifelike idle micro-glance every 6 seconds
    if (now - lastBlinkOrGlanceMs >= 6000) {
      lastBlinkOrGlanceMs = now;
      static int8_t glanceDir = 1;
      tgtEyeLR = EYE_LR_CENTER + (glanceDir * 10);
      glanceDir = -glanceDir;
    }
  }
}

void stepServos(unsigned long now) {
  if (now - lastServoTickMs < 20) return; // 50 Hz servo update cadence
  lastServoTickMs = now;

  tgtEyeLR = clampAngle(tgtEyeLR, EYE_LR_MIN, EYE_LR_MAX);
  tgtEyeUD = clampAngle(tgtEyeUD, EYE_UD_MIN, EYE_UD_MAX);
  tgtMouth = clampAngle(tgtMouth, MOUTH_CLOSED, MOUTH_OPEN);
  tgtHead  = clampAngle(tgtHead,  HEAD_MIN, HEAD_MAX);

  curEyeLR = stepToward(curEyeLR, tgtEyeLR, 3);
  curEyeUD = stepToward(curEyeUD, tgtEyeUD, 3);
  curMouth = stepToward(curMouth, tgtMouth, 8);
  curHead  = stepToward(curHead,  tgtHead,  2);

  eyeLRServo.write(curEyeLR);
  eyeUDServo.write(curEyeUD);
  mouthServo.write(curMouth);
  headServo.write(curHead);
}

void setup() {
  Serial.begin(115200);
  espSerial.begin(ESP_BAUD);

  eyeLRServo.attach(PIN_EYE_LR);
  eyeUDServo.attach(PIN_EYE_UD);
  mouthServo.attach(PIN_MOUTH);
  headServo.attach(PIN_HEAD);

  eyeLRServo.write(EYE_LR_CENTER);
  eyeUDServo.write(EYE_UD_CENTER);
  mouthServo.write(MOUTH_CLOSED);
  headServo.write(HEAD_CENTER);

  Serial.println("AI Humanoid Robot V2 - Arduino UNO Motion Controller Ready");
}

void loop() {
  // Read commands from ESP32 SoftwareSerial
  while (espSerial.available()) {
    char c = (char)espSerial.read();
    if (c == '\n' || c == '\r') {
      if (rxBuffer.length() > 0) {
        applyCommand(rxBuffer);
        rxBuffer = "";
      }
    } else if (rxBuffer.length() < 48) {
      rxBuffer += c;
    }
  }

  // Also allow manual serial commands from Arduino IDE Serial Monitor for testing
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (rxBuffer.length() > 0) {
        applyCommand(rxBuffer);
        rxBuffer = "";
      }
    } else if (rxBuffer.length() < 48) {
      rxBuffer += c;
    }
  }

  unsigned long now = millis();
  updateAnimations(now);
  stepServos(now);
}
