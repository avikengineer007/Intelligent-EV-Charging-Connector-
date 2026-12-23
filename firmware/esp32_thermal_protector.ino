/*
 * Intelligent EV Charging Connector with Thermal Fault Prevention
 * Target: ESP32-WROOM-32 (12-24 V DC Low-Voltage Prototype ONLY)
 *
 * SAFETY: Prototype on 12-24 V DC with resistive load only.
 * Hardware thermal cutoff (KSD9700 80C NC) must be wired in series with relay coil.
 */

#include <Arduino.h>
#include <Wire.h>
#include <esp_task_wdt.h>
#include <math.h>

// Pin Definitions
#define PIN_TEMP_C1     34
#define PIN_TEMP_C2     35
#define PIN_TEMP_CABLE  32
#define PIN_TEMP_AMB    33
#define PIN_PWM_LOAD    25
#define PIN_PWM_PILOT   26
#define PIN_RELAY_CTRL  27
#define PIN_RESET_BTN   14
#define PIN_STATUS_LED  2

// Configurable Thresholds (Reference: IEC 62196-1 50 K terminal rise - verify against standard)
const float WARN_RISE_K       = 35.0f;
const float DERATE_RISE_K     = 42.0f;
const float SHUTDOWN_RISE_K   = 50.0f;
const float HYSTERESIS_K      = 3.0f;
const float MAX_ABS_TEMP_C    = 85.0f;
const float MAX_IMBALANCE_K   = 10.0f;
const float MIN_PILOT_A       = 6.0f;   // IEC 61851-1 / SAE J1772 minimum
const float MAX_PILOT_A       = 32.0f;
const float OVERCURRENT_A     = 36.0f;
const float EMA_ALPHA         = 0.3f;

enum State { NORMAL, WARNING, DERATE, SHUTDOWN };
State currentState = NORMAL;
bool latchedShutdown = false;
String faultReason = "";

float fC1 = 25.0f, fC2 = 25.0f, fCab = 25.0f, fAmb = 25.0f;
bool filterInit = false;

float readNTC(int pin) {
  int raw = analogRead(pin);
  if (raw <= 10 || raw >= 4085) return -99.0f; // Open or short fault
  float vRatio = (4095.0f / (float)raw) - 1.0f;
  float rNtc = 10000.0f / vRatio;
  float invT = (1.0f / 298.15f) + (1.0f / 3950.0f) * logf(rNtc / 10000.0f);
  return (1.0f / invT) - 273.15f;
}

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22);
  pinMode(PIN_RELAY_CTRL, OUTPUT);
  pinMode(PIN_STATUS_LED, OUTPUT);
  pinMode(PIN_RESET_BTN, INPUT_PULLUP);

  ledcSetup(0, 1000, 8); // 1 kHz PWM for load
  ledcAttachPin(PIN_PWM_LOAD, 0);
  ledcSetup(1, 1000, 8); // 1 kHz PWM for Control Pilot sim
  ledcAttachPin(PIN_PWM_PILOT, 1);

  esp_task_wdt_init(3, true); // 3s hardware watchdog
  esp_task_wdt_add(NULL);
  digitalWrite(PIN_RELAY_CTRL, HIGH);
}

void loop() {
  esp_task_wdt_reset();

  if (digitalRead(PIN_RESET_BTN) == LOW && latchedShutdown) {
    latchedShutdown = false;
    faultReason = "";
    currentState = NORMAL;
    filterInit = false;
  }

  float tC1 = readNTC(PIN_TEMP_C1);
  float tC2 = readNTC(PIN_TEMP_C2);
  float tCab = readNTC(PIN_TEMP_CABLE);
  float tAmb = readNTC(PIN_TEMP_AMB);

  // Placeholder for INA226 I2C read (replace with INA226 library call on hardware)
  float currentA = 20.0f;
  float voltageV = 24.0f;

  if (tC1 < -20.0f || tC2 < -20.0f || tCab < -20.0f || tAmb < -20.0f ||
      tC1 > 130.0f || tC2 > 130.0f) {
    latchedShutdown = true;
    faultReason = "SENSOR_FAULT";
  }

  if (currentA > OVERCURRENT_A) {
    latchedShutdown = true;
    faultReason = "OVERCURRENT";
  }

  if (!filterInit) {
    fC1 = tC1; fC2 = tC2; fCab = tCab; fAmb = tAmb;
    filterInit = true;
  } else {
    fC1 = EMA_ALPHA * tC1 + (1.0f - EMA_ALPHA) * fC1;
    fC2 = EMA_ALPHA * tC2 + (1.0f - EMA_ALPHA) * fC2;
    fCab = EMA_ALPHA * tCab + (1.0f - EMA_ALPHA) * fCab;
    fAmb = EMA_ALPHA * tAmb + (1.0f - EMA_ALPHA) * fAmb;
  }

  float tMax = max(fC1, max(fC2, fCab));
  float riseK = tMax - fAmb;
  float imbalanceK = fabsf(fC1 - fC2);

  if (riseK >= SHUTDOWN_RISE_K || tMax >= MAX_ABS_TEMP_C) {
    latchedShutdown = true;
    faultReason = "THERMAL_LIMIT";
  }

  float iLimitA = MAX_PILOT_A;
  if (latchedShutdown) {
    currentState = SHUTDOWN;
    iLimitA = 0.0f;
  } else if (riseK >= DERATE_RISE_K || (currentState == DERATE && riseK >= DERATE_RISE_K - HYSTERESIS_K)) {
    currentState = DERATE;
    float frac = constrain((riseK - DERATE_RISE_K) / (SHUTDOWN_RISE_K - DERATE_RISE_K), 0.0f, 1.0f);
    iLimitA = MAX_PILOT_A * (1.0f - 0.85f * frac);
    if (iLimitA < MIN_PILOT_A) {
      latchedShutdown = true;
      faultReason = "DERATE_BELOW_6A";
      currentState = SHUTDOWN;
      iLimitA = 0.0f;
    }
  } else if (riseK >= WARN_RISE_K || imbalanceK >= MAX_IMBALANCE_K ||
             (currentState == WARNING && riseK >= WARN_RISE_K - HYSTERESIS_K)) {
    currentState = WARNING;
  } else {
    currentState = NORMAL;
  }

  digitalWrite(PIN_RELAY_CTRL, (currentState == SHUTDOWN) ? LOW : HIGH);
  uint8_t loadDuty = (uint8_t)constrain((iLimitA / MAX_PILOT_A) * 255.0f, 0.0f, 255.0f);
  uint8_t pilotDuty = (iLimitA < MIN_PILOT_A) ? 0 : (uint8_t)constrain((iLimitA / 0.6f) * 2.55f, 25.0f, 217.0f);
  ledcWrite(0, loadDuty);
  ledcWrite(1, pilotDuty);

  Serial.printf("{\"t_c1\":%.2f,\"t_c2\":%.2f,\"t_amb\":%.2f,\"rise_k\":%.2f,\"i_lim\":%.2f,\"state\":%d}\n",
                fC1, fC2, fAmb, riseK, iLimitA, (int)currentState);
  delay(1000);
}
