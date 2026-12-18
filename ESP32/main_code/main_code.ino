#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <WiFi.h>
#include <Preferences.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <time.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <SensirionI2cSps30.h>
#include <SensirionI2cSht4x.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>

#if __has_include(<VOCGasIndexAlgorithm.h>) && __has_include(<NOxGasIndexAlgorithm.h>)
  #define HAS_SENSIRION_GAS_INDEX 1
  #include <VOCGasIndexAlgorithm.h>
  #include <NOxGasIndexAlgorithm.h>
#else
  #define HAS_SENSIRION_GAS_INDEX 0
#endif

// Copy secrets.example.h -> secrets.h to set Firebase RTDB URL/token
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif

// --- Pin & timing configuration ---
#define I2C_SDA_PIN 21
#define I2C_SCL_PIN 22
#define SGP41_I2C_ADDR 0x59

// Standard ESP32 VSPI pins: SCK=18, MISO=19, MOSI=23, CS=5
#define SD_CS_PIN 5
#define SD_LOG_PATH "/air_quality_log.csv"

// Hold BOOT button (GPIO 0) for 3s to clear saved Wi-Fi and restart BLE provisioning
#define WIFI_RESET_PIN 0

// 4-wire PC/CPU PWM Fan (Intel 25 kHz PWM spec)
// Pin 1 (Black)      -> 12V PSU GND + ESP32 GND (common ground required)
// Pin 2 (Yellow/Red) -> External +12V power supply (NEVER connect 12V to ESP32)
// Pin 3 (Green/Yel)  -> GPIO 26 (Tachometer open-collector output, 2 pulses/rev)
// Pin 4 (Blue)       -> GPIO 25 (25 kHz 3.3V PWM speed control)
#define FAN_PWM_PIN 25
#define FAN_TACH_PIN 26
static const uint32_t FAN_PWM_FREQ_HZ = 25000;
static const uint8_t FAN_PWM_RES_BITS = 8;

// --- BLE GATT UUIDs (must match web-dashboard/src/services/ble.ts) ---
#define BLE_SERVICE_UUID      "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
#define BLE_CHAR_SERIAL_UUID  "beb5483e-36e1-4688-b7f5-ea07361b26a8"
#define BLE_CHAR_WIFI_UUID    "beb5483e-36e1-4688-b7f5-ea07361b26a9"
#define BLE_CHAR_STATUS_UUID  "beb5483e-36e1-4688-b7f5-ea07361b26aa"

static const unsigned long SAMPLE_INTERVAL_MS = 5000;   // 5s live cadence (matches web UI)
static const unsigned long HISTORY_INTERVAL_MS = 60000; // 60s history snapshot to RTDB
static const unsigned long SPS30_CALIBRATION_MS = 12000; // 10s SPS30 fan clean + 2s stabilization pause
static const unsigned long SGP41_INTERVAL_MS = 1000;    // 1 Hz SGP41 conditioning/sampling cadence
static const uint8_t SGP41_CONDITIONING_TICKS = 10;     // Datasheet max 10s conditioning on boot
static const unsigned long WIFI_CONNECT_TIMEOUT_MS = 15000;
static const unsigned long WIFI_RETRY_MS = 20000;

SensirionI2cSps30 sps30;
SensirionI2cSht4x sht4x;
Preferences prefs;

#if HAS_SENSIRION_GAS_INDEX
VOCGasIndexAlgorithm vocAlgorithm;
NOxGasIndexAlgorithm noxAlgorithm;
#endif

static BLECharacteristic* pSerialChar = nullptr;
static BLECharacteristic* pWifiChar = nullptr;
static BLECharacteristic* pStatusChar = nullptr;
static bool bleAdvertising = false;

static char errorMessage[64];
static int16_t error;

static bool sht41Available = false;
static bool sps30Available = false;
static bool sps30Calibrating = false;
static unsigned long sps30CalibrationEndMs = 0;
static bool sgp41Available = false;
static bool sgp41Conditioning = false;
static bool sgp41HasSample = false;
static uint8_t sgp41ConditioningTicks = 0;
static uint16_t latestSrawVoc = 0;
static uint16_t latestSrawNox = 0;
static int32_t latestVocIndex = 0;
static int32_t latestNoxIndex = 0;
static float lastShtTempC = 25.0f;
static float lastShtRhPct = 50.0f;
static bool lastShtValid = false;
static float vocBaselineEma = 0.0f;
static float noxBaselineEma = 0.0f;
static bool baselineInitialized = false;
static unsigned long lastSgp41TickMs = 0;
static bool sdCardReady = false;
static bool ntpConfigured = false;

static volatile bool pendingBleProvision = false;
static String pendingSsid = "";
static String pendingPass = "";

static String deviceSerial = "";
static String activeDeviceId = "";
static String savedSsid = "";
static String savedPass = "";

static unsigned long lastSampleMs = 0;
static unsigned long lastHistoryMs = 0;
static unsigned long lastWifiRetryMs = 0;
static unsigned long resetHoldStartMs = 0;

static bool purifierPower = true;
static String purifierMode = "auto";
static uint8_t purifierManualFanSpeed = 2;
static uint8_t purifierActiveFanSpeed = 1;
static String purifierStageLabel = "AUTO - QUIET";
static bool purifierUv = false;
static bool purifierAroma = false;
static bool purifierChildLock = false;
static uint8_t purifierBrightness = 100;

static volatile uint32_t fanTachPulses = 0;
static unsigned long lastFanRpmMs = 0;
static uint16_t purifierFanRpm = 0;
static uint8_t purifierFanDutyPct = 0;
static int8_t lastAppliedFanStage = -1;
static bool fanPwmAttached = false;

static unsigned long lastControlPollMs = 0;
static unsigned long noticeClearAtMs = 0;
static const unsigned long CONTROL_POLL_INTERVAL_MS = 1500;

static WiFiClientSecure fbClient;
static HTTPClient fbHttp;
static bool fbClientReady = false;

struct SensorSnapshot {
  bool sht41Ok;
  float temperature;
  float humidity;

  bool sps30Ok;
  float mc1p0;
  float mc2p5;
  float mc4p0;
  float mc10p0;
  float pm0p3To1p0;
  float pm1p0To2p5;
  float pm2p5To4p0;
  float pm4p0To10p0;
  float typicalParticleSize;

  bool sgp41Ok;
  bool sgp41Conditioning;
  uint16_t srawVoc;
  uint16_t srawNox;
  int32_t vocIndex;
  int32_t noxIndex;
  float tvocUgM3;

  bool highHumiditySwelling;
  float growthFactor;
  float correctedPm25;
  float correctedPm10;
};

#include "display_ui.h"

static SensorSnapshot lastSnapshot = {};
static bool hasSensorSnapshot = false;
static unsigned long lastDisplayRefreshMs = 0;

static void IRAM_ATTR onFanTachPulse() {
  fanTachPulses++;
}

static void applyFanPwmOutput() {
  static const uint8_t STAGE_DUTY_PCT[6] = { 0, 30, 50, 72, 88, 100 };
  uint8_t stage = purifierPower ? constrain(purifierActiveFanSpeed, 0, 5) : 0;
  uint8_t pct = STAGE_DUTY_PCT[stage];

  if (stage >= 5) {
    // Release GPIO 25 to high-impedance INPUT (floating) at TURBO/100% so the
    // fan's internal 5V pull-up drives true 100% max RPM instead of 3.3V clamp.
    if (fanPwmAttached) {
      ledcDetach(FAN_PWM_PIN);
      fanPwmAttached = false;
    }
    pinMode(FAN_PWM_PIN, INPUT);
  } else {
    if (!fanPwmAttached) {
      ledcAttach(FAN_PWM_PIN, FAN_PWM_FREQ_HZ, FAN_PWM_RES_BITS);
      fanPwmAttached = true;
    }
    uint32_t duty = (static_cast<uint32_t>(pct) * 255U + 50U) / 100U;
    ledcWrite(FAN_PWM_PIN, duty);
  }

  purifierFanDutyPct = pct;
  if (static_cast<int8_t>(stage) != lastAppliedFanStage) {
    lastAppliedFanStage = static_cast<int8_t>(stage);
    Serial.printf("PWM Fan -> Stage %u (%u%% %s on GPIO %d)\n",
                  stage,
                  pct,
                  (stage >= 5) ? "MAX/FLOAT" : "duty @ 25 kHz",
                  FAN_PWM_PIN);
  }
}

static void initPwmFan() {
  fanPwmAttached = false;
  pinMode(FAN_TACH_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(FAN_TACH_PIN), onFanTachPulse, FALLING);
  lastFanRpmMs = millis();
  lastAppliedFanStage = -1;
  applyFanPwmOutput();
}

static void updateFanRpm() {
  unsigned long now = millis();
  unsigned long elapsed = now - lastFanRpmMs;
  if (elapsed < 2000) return;
  noInterrupts();
  uint32_t pulses = fanTachPulses;
  fanTachPulses = 0;
  interrupts();
  lastFanRpmMs = now;
  // Standard 4-wire CPU fans output 2 tachometer pulses per revolution
  purifierFanRpm = static_cast<uint16_t>((pulses * 30000UL) / elapsed);
}

static DisplaySystemState buildDisplaySystemState() {
  static char ipBuf[20];
  static char bleNameBuf[24];

  if (WiFi.status() == WL_CONNECTED) {
    String ipStr = WiFi.localIP().toString();
    strncpy(ipBuf, ipStr.c_str(), sizeof(ipBuf) - 1);
    ipBuf[sizeof(ipBuf) - 1] = '\0';
  } else {
    ipBuf[0] = '\0';
  }

  if (deviceSerial.length() >= 4) {
    String bName = "Aeris-" + deviceSerial.substring(deviceSerial.length() - 4);
    strncpy(bleNameBuf, bName.c_str(), sizeof(bleNameBuf) - 1);
    bleNameBuf[sizeof(bleNameBuf) - 1] = '\0';
  } else {
    strncpy(bleNameBuf, "Aeris", sizeof(bleNameBuf) - 1);
    bleNameBuf[sizeof(bleNameBuf) - 1] = '\0';
  }

  unsigned long remSec = 0;
  if (sps30Calibrating && millis() < sps30CalibrationEndMs) {
    remSec = (sps30CalibrationEndMs - millis() + 999) / 1000;
  }

  DisplaySystemState sys = {};
  sys.deviceId = activeDeviceId.c_str();
  sys.wifiConnected = (WiFi.status() == WL_CONNECTED);
  sys.wifiSsid = savedSsid.c_str();
  sys.ipAddress = ipBuf;
  sys.bleAdvertising = bleAdvertising;
  sys.bleName = bleNameBuf;
  sys.sht41Ok = sht41Available;
  sys.sps30Ok = sps30Available;
  sys.sgp41Ok = sgp41Available;
  sys.sdCardReady = sdCardReady;
  sys.sps30Calibrating = sps30Calibrating;
  sys.calRemainingSec = remSec;
  sys.sgp41Conditioning = sgp41Available && sgp41Conditioning;
  sys.hasSnapshot = hasSensorSnapshot;
  sys.purifierPower = purifierPower;
  sys.purifierMode = purifierMode.c_str();
  sys.fanSpeed = purifierActiveFanSpeed;
  sys.stageLabel = purifierStageLabel.c_str();
  sys.uvOn = purifierUv;
  sys.aromaOn = purifierAroma;
  sys.childLockOn = purifierChildLock;
  sys.brightness = purifierBrightness;
  return sys;
}

static void updatePurifierStage(const SensorSnapshot& s) {
  if (!purifierPower) {
    purifierActiveFanSpeed = 0;
    purifierStageLabel = "STANDBY";
    applyFanPwmOutput();
    return;
  }

  if (purifierMode == "turbo") {
    purifierActiveFanSpeed = 5;
    purifierStageLabel = "TURBO - MAX";
  } else if (purifierMode == "sleep") {
    purifierActiveFanSpeed = 1;
    purifierStageLabel = "SLEEP - QUIET";
  } else if (purifierMode == "eco") {
    purifierActiveFanSpeed = 1;
    purifierStageLabel = "ECO - GENTLE";
  } else if (purifierMode == "manual") {
    purifierActiveFanSpeed = constrain(purifierManualFanSpeed, 1, 5);
    purifierStageLabel = "MANUAL - SPD " + String(purifierActiveFanSpeed);
  } else {
    purifierMode = "auto";
    if (!hasSensorSnapshot || sps30Calibrating || !s.sps30Ok) {
      purifierActiveFanSpeed = 1;
      purifierStageLabel = sps30Calibrating ? "AUTO - PURGING" : "AUTO - QUIET";
      applyFanPwmOutput();
      return;
    }
    float pm25 = s.correctedPm25;
    int32_t voc = s.sgp41Ok ? s.vocIndex : 0;
    if (pm25 > 50.0f || voc > 250) {
      purifierActiveFanSpeed = 5;
      purifierStageLabel = "AUTO - TURBO";
    } else if (pm25 > 25.0f || voc > 180) {
      purifierActiveFanSpeed = 3;
      purifierStageLabel = "AUTO - HIGH";
    } else if (pm25 > 9.0f || voc > 130) {
      purifierActiveFanSpeed = 2;
      purifierStageLabel = "AUTO - NORMAL";
    } else {
      purifierActiveFanSpeed = 1;
      purifierStageLabel = "AUTO - QUIET";
    }
  }
  applyFanPwmOutput();
}

// Sensirion WELL Building Standard TVOC (µg/m3) conversion from VOC Index (1..500):
// TVOC_WELL [ug/m3] = (ln(501 - VOCIndex) - 6.24) * (-996.94)
static float vocIndexToWellUgM3(int32_t vocIndex) {
  int32_t clamped = constrain(vocIndex, 1, 500);
  float ugM3 = (logf(static_cast<float>(501 - clamped)) - 6.24f) * -996.94f;
  return fmaxf(0.0f, ugM3);
}

// --- SGP41 I2C protocol helpers (Sensirion 0x59, CRC-8 poly 0x31 init 0xFF) ---
static uint8_t sgp41Crc8(const uint8_t* data, size_t len) {
  uint8_t crc = 0xFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (uint8_t bit = 8; bit > 0; --bit) {
      crc = (crc & 0x80) ? static_cast<uint8_t>((crc << 1) ^ 0x31)
                         : static_cast<uint8_t>(crc << 1);
    }
  }
  return crc;
}

static void sgp41ComputeTicks(uint16_t& rhTicks, uint16_t& tTicks) {
  if (!lastShtValid) {
    rhTicks = 0x8000; // Default 50% RH
    tTicks = 0x6666;  // Default 25 C
    return;
  }
  float rh = fminf(fmaxf(lastShtRhPct, 0.0f), 100.0f);
  float temp = fminf(fmaxf(lastShtTempC, -45.0f), 130.0f);
  rhTicks = static_cast<uint16_t>(lroundf(rh * 65535.0f / 100.0f));
  tTicks = static_cast<uint16_t>(lroundf((temp + 45.0f) * 65535.0f / 175.0f));
}

static bool sgp41ReadWords(uint16_t* words, size_t wordCount) {
  size_t expectedBytes = wordCount * 3;
  size_t received = Wire.requestFrom(static_cast<uint8_t>(SGP41_I2C_ADDR), static_cast<uint8_t>(expectedBytes));
  if (received != expectedBytes) {
    return false;
  }
  for (size_t i = 0; i < wordCount; i++) {
    uint8_t buf[2];
    buf[0] = Wire.read();
    buf[1] = Wire.read();
    uint8_t crc = Wire.read();
    if (sgp41Crc8(buf, 2) != crc) {
      return false;
    }
    words[i] = (static_cast<uint16_t>(buf[0]) << 8) | buf[1];
  }
  return true;
}

static bool sgp41SendCmdWithComp(uint16_t cmd, uint16_t rhTicks, uint16_t tTicks) {
  uint8_t rhBytes[2] = { static_cast<uint8_t>(rhTicks >> 8), static_cast<uint8_t>(rhTicks & 0xFF) };
  uint8_t tBytes[2]  = { static_cast<uint8_t>(tTicks >> 8),  static_cast<uint8_t>(tTicks & 0xFF) };

  Wire.beginTransmission(SGP41_I2C_ADDR);
  Wire.write(static_cast<uint8_t>(cmd >> 8));
  Wire.write(static_cast<uint8_t>(cmd & 0xFF));
  Wire.write(rhBytes[0]);
  Wire.write(rhBytes[1]);
  Wire.write(sgp41Crc8(rhBytes, 2));
  Wire.write(tBytes[0]);
  Wire.write(tBytes[1]);
  Wire.write(sgp41Crc8(tBytes, 2));
  return Wire.endTransmission() == 0;
}

static bool sgp41GetSerialNumber(uint16_t serial[3]) {
  Wire.beginTransmission(SGP41_I2C_ADDR);
  Wire.write(0x36);
  Wire.write(0x82);
  if (Wire.endTransmission() != 0) {
    return false;
  }
  delay(2);
  return sgp41ReadWords(serial, 3);
}

static bool sgp41ExecuteConditioning(uint16_t rhTicks, uint16_t tTicks, uint16_t& srawVoc) {
  if (!sgp41SendCmdWithComp(0x2612, rhTicks, tTicks)) {
    return false;
  }
  delay(55);
  return sgp41ReadWords(&srawVoc, 1);
}

static bool sgp41MeasureRawSignals(uint16_t rhTicks, uint16_t tTicks, uint16_t& srawVoc, uint16_t& srawNox) {
  if (!sgp41SendCmdWithComp(0x2619, rhTicks, tTicks)) {
    return false;
  }
  delay(55);
  uint16_t words[2] = { 0, 0 };
  if (!sgp41ReadWords(words, 2)) {
    return false;
  }
  srawVoc = words[0];
  srawNox = words[1];
  return true;
}

static void tickSgp41() {
  if (!sgp41Available) return;

  unsigned long now = millis();
  if (now - lastSgp41TickMs < SGP41_INTERVAL_MS && lastSgp41TickMs != 0) {
    return;
  }
  lastSgp41TickMs = now;

  uint16_t rhTicks = 0x8000;
  uint16_t tTicks = 0x6666;
  sgp41ComputeTicks(rhTicks, tTicks);

  if (sgp41ConditioningTicks < SGP41_CONDITIONING_TICKS) {
    uint16_t condVoc = 0;
    if (sgp41ExecuteConditioning(rhTicks, tTicks, condVoc)) {
      latestSrawVoc = condVoc;
      sgp41ConditioningTicks++;
      sgp41Conditioning = (sgp41ConditioningTicks < SGP41_CONDITIONING_TICKS);
      if (!sgp41Conditioning) {
        Serial.println("SGP41 10s conditioning complete. Starting VOC + NOx measurements.");
      }
    } else {
      Serial.println("SGP41 conditioning I2C read error.");
    }
    return;
  }

  uint16_t rawVoc = 0;
  uint16_t rawNox = 0;
  if (!sgp41MeasureRawSignals(rhTicks, tTicks, rawVoc, rawNox)) {
    Serial.println("SGP41 raw measurement I2C error.");
    sgp41HasSample = false;
    return;
  }

  latestSrawVoc = rawVoc;
  latestSrawNox = rawNox;
  sgp41Conditioning = false;
  sgp41HasSample = true;

#if HAS_SENSIRION_GAS_INDEX
  int32_t vocIdx = vocAlgorithm.process(rawVoc);
  int32_t noxIdx = noxAlgorithm.process(rawNox);
  latestVocIndex = (vocIdx > 0) ? vocIdx : 100;
  latestNoxIndex = (noxIdx > 0) ? noxIdx : 1;
#else
  // Adaptive baseline fallback when Sensirion Gas Index Algorithm library is not installed:
  // SRAW_VOC drops with higher reducing gases (VOCs); SRAW_NOX rises with oxidizing gases (NOx).
  if (!baselineInitialized) {
    vocBaselineEma = static_cast<float>(rawVoc);
    noxBaselineEma = static_cast<float>(rawNox);
    baselineInitialized = true;
  } else {
    // Slow baseline adaptation (~15-minute EMA at 1 Hz)
    vocBaselineEma = vocBaselineEma * 0.9988f + static_cast<float>(rawVoc) * 0.0012f;
    noxBaselineEma = noxBaselineEma * 0.9995f + static_cast<float>(rawNox) * 0.0005f;
  }
  float vocDelta = vocBaselineEma - static_cast<float>(rawVoc);
  float noxDelta = static_cast<float>(rawNox) - noxBaselineEma;
  latestVocIndex = constrain(static_cast<int32_t>(lroundf(100.0f + vocDelta * 0.12f)), 1, 500);
  latestNoxIndex = constrain(static_cast<int32_t>(lroundf(1.0f + fmaxf(0.0f, noxDelta) * 0.08f)), 1, 500);
#endif
}

static String generateDeviceSerial() {
  uint64_t chipMac = ESP.getEfuseMac();
  char buf[20];
  snprintf(
    buf,
    sizeof(buf),
    "AERIS-%04X%08X",
    static_cast<uint16_t>((chipMac >> 32) & 0xFFFF),
    static_cast<uint32_t>(chipMac & 0xFFFFFFFF)
  );
  return String(buf);
}

static void notifyBleStatus(const String& status) {
  if (!pStatusChar) return;
  pStatusChar->setValue(status.c_str());
  pStatusChar->notify();
  Serial.println("BLE Status -> " + status);
}

static String extractJsonField(const String& json, const String& key) {
  String pattern = "\"" + key + "\"";
  int keyIdx = json.indexOf(pattern);
  if (keyIdx < 0) return "";
  int colonIdx = json.indexOf(':', keyIdx + pattern.length());
  if (colonIdx < 0) return "";
  int firstQuote = json.indexOf('"', colonIdx + 1);
  if (firstQuote < 0) return "";
  int secondQuote = firstQuote + 1;
  while (secondQuote < static_cast<int>(json.length())) {
    if (json[secondQuote] == '"' && json[secondQuote - 1] != '\\') break;
    secondQuote++;
  }
  if (secondQuote >= static_cast<int>(json.length())) return "";
  return json.substring(firstQuote + 1, secondQuote);
}

class WifiWriteCallback : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* pCharacteristic) override {
    String raw = pCharacteristic->getValue().c_str();
    raw.trim();
    if (raw.isEmpty()) return;

    String ssid;
    String pass;
    if (raw.startsWith("{")) {
      ssid = extractJsonField(raw, "ssid");
      pass = extractJsonField(raw, "password");
    } else {
      int sep = raw.indexOf('\n');
      if (sep >= 0) {
        ssid = raw.substring(0, sep);
        pass = raw.substring(sep + 1);
      } else {
        ssid = raw;
      }
    }
    ssid.trim();
    pass.trim();

    if (!ssid.isEmpty()) {
      pendingSsid = ssid;
      pendingPass = pass;
      pendingBleProvision = true;
    }
  }
};

class AerisBleServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer* pServer) override {
    (void)pServer;
    Serial.println("BLE client connected.");
  }
  void onDisconnect(BLEServer* pServer) override {
    (void)pServer;
    Serial.println("BLE client disconnected.");
    if (WiFi.status() != WL_CONNECTED) {
      BLEDevice::startAdvertising();
    }
  }
};

static void startBleProvisioning() {
  if (bleAdvertising) {
    BLEDevice::startAdvertising();
    return;
  }

  String bleName = "Aeris-" + deviceSerial.substring(deviceSerial.length() - 4);
  BLEDevice::init(bleName.c_str());
  BLEDevice::setMTU(256);
  BLEServer* pServer = BLEDevice::createServer();
  pServer->setCallbacks(new AerisBleServerCallbacks());

  BLEService* pService = pServer->createService(BLE_SERVICE_UUID);

  pSerialChar = pService->createCharacteristic(
    BLE_CHAR_SERIAL_UUID,
    BLECharacteristic::PROPERTY_READ
  );
  pSerialChar->setValue(activeDeviceId.c_str());

  pWifiChar = pService->createCharacteristic(
    BLE_CHAR_WIFI_UUID,
    BLECharacteristic::PROPERTY_WRITE
  );
  pWifiChar->setCallbacks(new WifiWriteCallback());

  pStatusChar = pService->createCharacteristic(
    BLE_CHAR_STATUS_UUID,
    BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY
  );
  pStatusChar->addDescriptor(new BLE2902());
  String initialStatus = "READY|" + activeDeviceId;
  pStatusChar->setValue(initialStatus.c_str());

  pService->start();

  BLEAdvertising* pAdvertising = BLEDevice::getAdvertising();
  pAdvertising->addServiceUUID(BLE_SERVICE_UUID);
  pAdvertising->setScanResponse(true);
  pAdvertising->setMinPreferred(0x06);
  BLEDevice::startAdvertising();

  bleAdvertising = true;
  Serial.printf("BLE Provisioning active: %s (S/N: %s)\n", bleName.c_str(), activeDeviceId.c_str());
}

static void stopBleProvisioning() {
  if (!bleAdvertising) return;
  BLEDevice::stopAdvertising();
  BLEDevice::deinit(true);
  pSerialChar = nullptr;
  pWifiChar = nullptr;
  pStatusChar = nullptr;
  bleAdvertising = false;
  Serial.printf("BLE stopped to free heap for TLS (%u bytes free).\n", ESP.getFreeHeap());
}

static String getIsoUtcTimestamp() {
  struct tm timeinfo;
  if (!getLocalTime(&timeinfo, 10)) {
    return "";
  }
  char buf[25];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &timeinfo);
  return String(buf);
}

static void loadWifiCredentials() {
  prefs.begin("aeris-wifi", true);
  savedSsid = prefs.getString("ssid", "");
  savedPass = prefs.getString("pass", "");
  prefs.end();

  if (savedSsid.isEmpty() && String(WIFI_SSID) != "YOUR_WIFI_SSID") {
    savedSsid = String(WIFI_SSID);
    savedPass = String(WIFI_PASSWORD);
  }
}

static void saveWifiCredentials(const String& ssid, const String& pass) {
  prefs.begin("aeris-wifi", false);
  prefs.putString("ssid", ssid);
  prefs.putString("pass", pass);
  prefs.end();
  savedSsid = ssid;
  savedPass = pass;
}

static void clearWifiCredentials() {
  prefs.begin("aeris-wifi", false);
  prefs.clear();
  prefs.end();
  savedSsid = "";
  savedPass = "";
}

static bool connectSta(const String& ssid, const String& pass) {
  if (ssid.isEmpty()) return false;

  Serial.print("Connecting to Wi-Fi: ");
  Serial.println(ssid);

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid.c_str(), pass.c_str());

  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < WIFI_CONNECT_TIMEOUT_MS) {
    delay(250);
    Serial.print(".");
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi connected! IP: ");
    Serial.println(WiFi.localIP());
    configTime(0, 0, "pool.ntp.org", "time.nist.gov");
    ntpConfigured = true;
    return true;
  }

  Serial.println("Wi-Fi connection failed.");
  return false;
}

static void initSdCard() {
  if (!SD.begin(SD_CS_PIN)) {
    Serial.println("SD card init failed (check wiring/card). Continuing without SD.");
    sdCardReady = false;
    return;
  }

  sdCardReady = true;
  if (!SD.exists(SD_LOG_PATH)) {
    File file = SD.open(SD_LOG_PATH, FILE_WRITE);
    if (file) {
      file.println(
        "uptime_ms,iso_utc,sht41_ok,temperature_c,humidity_rh,"
        "sps30_ok,pm1_0_ug_m3,pm2_5_ug_m3,pm4_0_ug_m3,pm10_0_ug_m3,"
        "pm_0p3_1p0,pm_1p0_2p5,pm_2p5_4p0,pm_4p0_10p0,typical_size_um,"
        "sgp41_ok,sraw_voc,sraw_nox,voc_index,nox_index"
      );
      file.close();
      Serial.println("SD card ready. Created " SD_LOG_PATH);
    } else {
      Serial.println("SD card warning: failed to create log header.");
    }
  } else {
    Serial.println("SD card ready. Appending to " SD_LOG_PATH);
  }
}

static void logToSdCard(const SensorSnapshot& s, unsigned long uptimeMs, const String& isoUtc) {
  if (!sdCardReady) return;

  File file = SD.open(SD_LOG_PATH, FILE_APPEND);
  if (!file) {
    Serial.println("SD write error: could not open " SD_LOG_PATH);
    return;
  }

  file.printf(
    "%lu,%s,%d,%.2f,%.2f,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%u,%u,%ld,%ld\n",
    uptimeMs,
    isoUtc.c_str(),
    s.sht41Ok ? 1 : 0,
    s.temperature,
    s.humidity,
    s.sps30Ok ? 1 : 0,
    s.mc1p0,
    s.mc2p5,
    s.mc4p0,
    s.mc10p0,
    s.pm0p3To1p0,
    s.pm1p0To2p5,
    s.pm2p5To4p0,
    s.pm4p0To10p0,
    s.typicalParticleSize,
    s.sgp41Ok ? 1 : 0,
    s.srawVoc,
    s.srawNox,
    static_cast<long>(s.vocIndex),
    static_cast<long>(s.noxIndex)
  );
  file.close();
}

static void ensureWifiConnected() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!ntpConfigured) {
      Serial.print("Wi-Fi connected! IP: ");
      Serial.println(WiFi.localIP());
      configTime(0, 0, "pool.ntp.org", "time.nist.gov");
      ntpConfigured = true;
    }
    return;
  }

  if (savedSsid.isEmpty()) return;

  unsigned long now = millis();
  if (now - lastWifiRetryMs < WIFI_RETRY_MS && lastWifiRetryMs != 0) {
    return;
  }
  lastWifiRetryMs = now;
  WiFi.begin(savedSsid.c_str(), savedPass.c_str());
}

static String buildFirebaseUrl(const String& path) {
  String url = String(FIREBASE_DATABASE_URL) + path + ".json";
  if (strlen(FIREBASE_AUTH_TOKEN) > 0) {
    url += "?auth=" + String(FIREBASE_AUTH_TOKEN);
  }
  return url;
}

static String buildLivePayload(const SensorSnapshot& s, unsigned long uptimeMs, const String& isoUtc) {
  unsigned long calRemainingSec = 0;
  if (sps30Calibrating && millis() < sps30CalibrationEndMs) {
    calRemainingSec = (sps30CalibrationEndMs - millis() + 999) / 1000;
  }

  String json = "{";
  json += "\"deviceId\":\"" + activeDeviceId + "\",";
  json += "\"serialNumber\":\"" + deviceSerial + "\",";
  json += "\"uptimeMs\":" + String(uptimeMs) + ",";
  json += "\"calibrating\":" + String(sps30Calibrating ? "true" : "false") + ",";
  json += "\"calibrationRemainingSec\":" + String(calRemainingSec) + ",";
  json += "\"sgp41Conditioning\":" + String(s.sgp41Conditioning ? "true" : "false") + ",";
  if (isoUtc.length() > 0) {
    json += "\"updatedAt\":\"" + isoUtc + "\",";
  }

  json += "\"sensors\":{";
  json += "\"pm1\":" + (s.sps30Ok ? String(s.mc1p0, 2) : String("null")) + ",";
  json += "\"pm25\":" + (s.sps30Ok ? String(s.mc2p5, 2) : String("null")) + ",";
  json += "\"pm4\":" + (s.sps30Ok ? String(s.mc4p0, 2) : String("null")) + ",";
  json += "\"pm10\":" + (s.sps30Ok ? String(s.mc10p0, 2) : String("null")) + ",";
  json += "\"temperature\":" + (s.sht41Ok ? String(s.temperature, 2) : String("null")) + ",";
  json += "\"humidity\":" + (s.sht41Ok ? String(s.humidity, 2) : String("null")) + ",";
  json += "\"typicalParticleSize\":" + (s.sps30Ok ? String(s.typicalParticleSize, 2) : String("null")) + ",";
  json += "\"tvoc\":" + (s.sgp41Ok ? String(s.vocIndex) : String("null")) + ",";
  json += "\"nox\":" + (s.sgp41Ok ? String(s.noxIndex) : String("null")) + ",";
  json += "\"vocIndex\":" + (s.sgp41Ok ? String(s.vocIndex) : String("null")) + ",";
  json += "\"noxIndex\":" + (s.sgp41Ok ? String(s.noxIndex) : String("null")) + ",";
  json += "\"tvocUgM3\":" + (s.sgp41Ok ? String(s.tvocUgM3, 2) : String("null")) + ",";
  json += "\"srawVoc\":" + ((s.sgp41Ok || s.sgp41Conditioning) ? String(s.srawVoc) : String("null")) + ",";
  json += "\"srawNox\":" + (s.sgp41Ok ? String(s.srawNox) : String("null"));
  json += "},";

  json += "\"available\":{";
  json += "\"pm1\":" + String(s.sps30Ok ? "true" : "false") + ",";
  json += "\"pm25\":" + String(s.sps30Ok ? "true" : "false") + ",";
  json += "\"pm10\":" + String(s.sps30Ok ? "true" : "false") + ",";
  json += "\"tps\":" + String(s.sps30Ok ? "true" : "false") + ",";
  json += "\"temperature\":" + String(s.sht41Ok ? "true" : "false") + ",";
  json += "\"humidity\":" + String(s.sht41Ok ? "true" : "false") + ",";
  json += "\"co2\":false,";
  json += "\"tvoc\":" + String((s.sgp41Ok || s.sgp41Conditioning) ? "true" : "false") + ",";
  json += "\"nox\":" + String((s.sgp41Ok || s.sgp41Conditioning) ? "true" : "false");
  json += "},";

  json += "\"sdCard\":{";
  json += "\"ready\":" + String(sdCardReady ? "true" : "false") + ",";
  json += "\"logFile\":\"" SD_LOG_PATH "\"";
  json += "},";

  json += "\"humidityCorrection\":{";
  json += "\"active\":" + String(s.growthFactor > 1.01f ? "true" : "false") + ",";
  json += "\"highSwelling\":" + String(s.highHumiditySwelling ? "true" : "false") + ",";
  json += "\"growthFactor\":" + String(s.growthFactor, 2) + ",";
  json += "\"correctedPm25\":" + (s.sps30Ok ? String(s.correctedPm25, 2) : String("null")) + ",";
  json += "\"correctedPm10\":" + (s.sps30Ok ? String(s.correctedPm10, 2) : String("null")) + ",";
  json += "\"warning\":\"" + String(s.highHumiditySwelling ? "High Humidity Aerosol Swelling" : "") + "\"";
  json += "},";

  json += "\"control\":{";
  json += "\"power\":" + String(purifierPower ? "true" : "false") + ",";
  json += "\"mode\":\"" + purifierMode + "\",";
  json += "\"fanSpeed\":" + String(purifierActiveFanSpeed) + ",";
  json += "\"fanDutyPct\":" + String(purifierFanDutyPct) + ",";
  json += "\"fanRpm\":" + String(purifierFanRpm) + ",";
  json += "\"uv\":" + String(purifierUv ? "true" : "false") + ",";
  json += "\"aroma\":" + String(purifierAroma ? "true" : "false") + ",";
  json += "\"childLock\":" + String(purifierChildLock ? "true" : "false") + ",";
  json += "\"brightness\":" + String(purifierBrightness) + ",";
  json += "\"stage\":\"" + purifierStageLabel + "\"";
  json += "}";

  json += "}";
  return json;
}

static void ensureFirebaseClient() {
  if (!fbClientReady) {
    fbClient.setInsecure();
    fbHttp.setReuse(true);
    fbClientReady = true;
  }
}

static bool parseJsonBool(const String& body, const char* key, bool& outVal) {
  String pattern = "\"" + String(key) + "\"";
  int idx = body.indexOf(pattern);
  if (idx < 0) return false;
  int colon = body.indexOf(':', idx + pattern.length());
  if (colon < 0) return false;
  String val = body.substring(colon + 1, min(static_cast<int>(body.length()), colon + 12));
  val.trim();
  if (val.startsWith("true")) {
    outVal = true;
    return true;
  }
  if (val.startsWith("false")) {
    outVal = false;
    return true;
  }
  return false;
}

static bool parseJsonInt(const String& body, const char* key, long& outVal) {
  String pattern = "\"" + String(key) + "\"";
  int idx = body.indexOf(pattern);
  if (idx < 0) return false;
  int colon = body.indexOf(':', idx + pattern.length());
  if (colon < 0) return false;
  int start = colon + 1;
  while (start < static_cast<int>(body.length()) && (body[start] == ' ' || body[start] == '\t')) {
    start++;
  }
  if (start >= static_cast<int>(body.length())) return false;
  char c = body[start];
  if (c != '-' && (c < '0' || c > '9')) return false;
  int end = start + 1;
  while (end < static_cast<int>(body.length()) && body[end] >= '0' && body[end] <= '9') {
    end++;
  }
  outVal = body.substring(start, end).toInt();
  return true;
}

static bool fetchControlFromFirebase() {
  if (WiFi.status() != WL_CONNECTED) return false;

  ensureFirebaseClient();
  String url = buildFirebaseUrl("/devices/" + activeDeviceId + "/control");
  fbHttp.setTimeout(3500);

  int httpCode = -1;
  for (int attempt = 0; attempt < 2; attempt++) {
    if (!fbHttp.begin(fbClient, url)) {
      fbClient.stop();
      continue;
    }
    httpCode = fbHttp.GET();
    if (httpCode > 0) break;
    fbHttp.end();
    fbClient.stop();
  }

  bool changed = false;
  if (httpCode == 200) {
    String body = fbHttp.getString();
    body.trim();
    if (body.length() > 2 && body != "null") {
      bool prevPower = purifierPower;
      String prevMode = purifierMode;
      uint8_t prevFan = purifierManualFanSpeed;
      bool prevUv = purifierUv;
      bool prevAroma = purifierAroma;
      bool prevLock = purifierChildLock;
      uint8_t prevBright = purifierBrightness;

      String nextMode = extractJsonField(body, "mode");
      nextMode.toLowerCase();
      if (nextMode == "auto" || nextMode == "manual" || nextMode == "sleep" || nextMode == "turbo" || nextMode == "eco") {
        purifierMode = nextMode;
      }

      bool bVal = false;
      if (parseJsonBool(body, "power", bVal)) purifierPower = bVal;
      if (parseJsonBool(body, "uv", bVal)) purifierUv = bVal;
      if (parseJsonBool(body, "aroma", bVal)) purifierAroma = bVal;
      if (parseJsonBool(body, "childLock", bVal)) purifierChildLock = bVal;

      long iVal = 0;
      if (parseJsonInt(body, "fanSpeed", iVal) && iVal >= 1 && iVal <= 5) {
        purifierManualFanSpeed = static_cast<uint8_t>(iVal);
      }
      if (parseJsonInt(body, "brightness", iVal) && iVal >= 0 && iVal <= 100) {
        purifierBrightness = static_cast<uint8_t>(iVal);
      }

      String notice = "";
      if (purifierPower != prevPower) {
        notice = purifierPower ? "Power -> ON" : "Power -> OFF";
      } else if (purifierMode != prevMode) {
        String upperMode = purifierMode;
        upperMode.toUpperCase();
        notice = "Mode -> " + upperMode;
      } else if (purifierManualFanSpeed != prevFan) {
        notice = "Fan -> SPD " + String(purifierManualFanSpeed);
      } else if (purifierUv != prevUv) {
        notice = purifierUv ? "UV-C -> ON" : "UV-C -> OFF";
      } else if (purifierAroma != prevAroma) {
        notice = purifierAroma ? "Aroma -> ON" : "Aroma -> OFF";
      } else if (purifierChildLock != prevLock) {
        notice = purifierChildLock ? "Lock -> ON" : "Lock -> OFF";
      } else if (purifierBrightness != prevBright) {
        notice = "Bright -> " + String(purifierBrightness) + "%";
      }

      if (notice.length() > 0) {
        changed = true;
        Serial.printf("App control sync: %s\n", notice.c_str());
        updatePurifierStage(lastSnapshot);
  Serial.printf("Fan: %s | %u%% PWM | %u RPM\n", purifierStageLabel.c_str(), purifierFanDutyPct, purifierFanRpm);
        displaySetNotice(notice.c_str());
        noticeClearAtMs = millis() + 3500;
        displayUpdate(lastSnapshot, buildDisplaySystemState());
      }
    }
  }
  fbHttp.end();
  return changed;
}

static void sendToFirebase(const String& method, const String& path, const String& payload) {
  if (WiFi.status() != WL_CONNECTED) return;

  ensureFirebaseClient();
  String url = buildFirebaseUrl(path);
  fbHttp.setTimeout(8000);

  int httpCode = -1;
  String response = "";
  for (int attempt = 0; attempt < 2; attempt++) {
    if (!fbHttp.begin(fbClient, url)) {
      fbClient.stop();
      continue;
    }
    fbHttp.addHeader("Content-Type", "application/json");
    httpCode = (method == "PUT") ? fbHttp.PUT(payload) : fbHttp.POST(payload);
    response = fbHttp.getString();
    if (httpCode > 0) break;
    fbHttp.end();
    fbClient.stop();
  }

  if (httpCode <= 0 || httpCode >= 400) {
    Serial.printf("Firebase %s error (%d, free heap %u): %s | %s\n",
                  method.c_str(), httpCode, ESP.getFreeHeap(),
                  fbHttp.errorToString(httpCode).c_str(), response.c_str());
  } else {
    Serial.printf("Firebase %s OK (%d) -> %s\n", method.c_str(), httpCode, path.c_str());
  }
  fbHttp.end();
}

static SensorSnapshot readAllSensors() {
  SensorSnapshot s = {};

  if (sht41Available) {
    error = sht4x.measureHighPrecision(s.temperature, s.humidity);
    if (error != 0) {
      Serial.print("SHT41 read error: ");
      errorToString(error, errorMessage, sizeof(errorMessage));
      Serial.println(errorMessage);
      s.sht41Ok = false;
    } else {
      s.sht41Ok = true;
      lastShtTempC = s.temperature;
      lastShtRhPct = s.humidity;
      lastShtValid = true;
      Serial.printf("Temp: %.2f C | Humidity: %.2f %%RH\n", s.temperature, s.humidity);
    }
  }

  if (sgp41Available) {
    s.sgp41Conditioning = sgp41Conditioning;
    s.srawVoc = latestSrawVoc;
    s.srawNox = latestSrawNox;
    if (sgp41HasSample && !sgp41Conditioning) {
      s.sgp41Ok = true;
      s.vocIndex = latestVocIndex;
      s.noxIndex = latestNoxIndex;
      s.tvocUgM3 = vocIndexToWellUgM3(s.vocIndex);
      Serial.printf(
        "SGP41 VOC Index: %ld (%.2f ug/m3 WELL) | NOx Index: %ld (SRAW_VOC=%u, SRAW_NOX=%u)\n",
        static_cast<long>(s.vocIndex),
        s.tvocUgM3,
        static_cast<long>(s.noxIndex),
        s.srawVoc,
        s.srawNox
      );
    } else {
      s.sgp41Ok = false;
      Serial.printf("SGP41 conditioning (%u/%u ticks)...\n",
                    sgp41ConditioningTicks, SGP41_CONDITIONING_TICKS);
    }
  }

  if (sps30Calibrating) {
    if (millis() >= sps30CalibrationEndMs) {
      sps30Calibrating = false;
      Serial.println("SPS30 fan cleaning & stabilization complete.");
    } else {
      unsigned long rem = (sps30CalibrationEndMs - millis() + 999) / 1000;
      Serial.printf("SPS30 cleaning & calibrating (%lu s remaining)...\n", rem);
    }
  }

  if (sps30Available && !sps30Calibrating) {
    uint16_t dataReadyFlag = 0;
    error = sps30.readDataReadyFlag(dataReadyFlag);
    if (error != 0) {
      Serial.print("SPS30 flag error: ");
      errorToString(error, errorMessage, sizeof(errorMessage));
      Serial.println(errorMessage);
    } else if (dataReadyFlag) {
      float nc0p5, nc1p0, nc2p5, nc4p0, nc10p0;
      error = sps30.readMeasurementValuesFloat(
        s.mc1p0, s.mc2p5, s.mc4p0, s.mc10p0,
        nc0p5, nc1p0, nc2p5, nc4p0, nc10p0,
        s.typicalParticleSize
      );
      if (error != 0) {
        Serial.print("SPS30 read error: ");
        errorToString(error, errorMessage, sizeof(errorMessage));
        Serial.println(errorMessage);
      } else {
        s.sps30Ok = true;
        s.pm0p3To1p0 = fmaxf(0.0f, s.mc1p0);
        s.pm1p0To2p5 = fmaxf(0.0f, s.mc2p5 - s.mc1p0);
        s.pm2p5To4p0 = fmaxf(0.0f, s.mc4p0 - s.mc2p5);
        s.pm4p0To10p0 = fmaxf(0.0f, s.mc10p0 - s.mc4p0);

        Serial.printf("PM1.0: %.2f | PM2.5: %.2f | PM4.0: %.2f | PM10: %.2f ug/m3\n",
                      s.mc1p0, s.mc2p5, s.mc4p0, s.mc10p0);
        Serial.printf("Typical Particle Size: %.2f um\n", s.typicalParticleSize);
      }
    }
  }

  // --- Dynamic κ-Köhler RH-Aware Hygroscopic Growth Correction ---
  // GF(RH) = 1 + kappa * (aw / (1 - aw)), kappa = 0.15, aw = clamp(RH, 0, 98) / 100
  s.growthFactor = 1.0f;
  s.highHumiditySwelling = false;
  if (s.sht41Ok && s.sps30Ok && s.humidity > 0.0f) {
    float rhClamped = fminf(fmaxf(s.humidity, 0.0f), 98.0f);
    float aw = rhClamped / 100.0f;
    s.growthFactor = 1.0f + 0.15f * (aw / (1.0f - aw));
    s.correctedPm25 = s.mc2p5 / s.growthFactor;
    s.correctedPm10 = s.mc10p0 / s.growthFactor;
    s.highHumiditySwelling = (s.growthFactor >= 1.45f);
    if (s.highHumiditySwelling) {
      Serial.printf("High Humidity Aerosol Swelling (RH %.2f%%, GF %.2f) -> Corrected PM2.5: %.2f ug/m3\n",
                    s.humidity, s.growthFactor, s.correctedPm25);
    }
  } else {
    s.correctedPm25 = s.mc2p5;
    s.correctedPm10 = s.mc10p0;
  }

  return s;
}

static void handlePendingBleProvision() {
  if (!pendingBleProvision) return;
  pendingBleProvision = false;

  notifyBleStatus("CONNECTING");
  displaySetNotice("Connecting WiFi");
  displayUpdate(lastSnapshot, buildDisplaySystemState());
  if (connectSta(pendingSsid, pendingPass)) {
    saveWifiCredentials(pendingSsid, pendingPass);
    notifyBleStatus("CONNECTED|" + activeDeviceId + "|" + WiFi.localIP().toString());
    displaySetNotice("Cloud sync ON");
    displayUpdate(lastSnapshot, buildDisplaySystemState());
    delay(1500); // Allow browser to receive BLE notification before freeing BLE heap
    stopBleProvisioning();
  } else {
    notifyBleStatus("FAILED");
    displaySetNotice("Wi-Fi failed");
    displayUpdate(lastSnapshot, buildDisplaySystemState());
    BLEDevice::startAdvertising();
  }
}

static void checkWifiResetButton() {
  if (digitalRead(WIFI_RESET_PIN) == LOW) {
    if (resetHoldStartMs == 0) {
      resetHoldStartMs = millis();
    } else if (millis() - resetHoldStartMs >= 3000) {
      Serial.println("BOOT button held 3s: clearing saved Wi-Fi and restarting into BLE setup...");
      displayShowBootStatus("Resetting saved Wi-Fi...", "Restarting into BLE setup");
      clearWifiCredentials();
      WiFi.disconnect(true);
      delay(300);
      ESP.restart();
    }
  } else {
    resetHoldStartMs = 0;
  }
}

void setup() {
  Serial.begin(115200);
  delay(500);
  pinMode(WIFI_RESET_PIN, INPUT_PULLUP);

  deviceSerial = generateDeviceSerial();
  activeDeviceId =
    (strlen(DEVICE_ID) == 0 || String(DEVICE_ID) == "AUTO")
      ? deviceSerial
      : String(DEVICE_ID);
  Serial.printf("Device S/N: %s (RTDB ID: %s)\n", deviceSerial.c_str(), activeDeviceId.c_str());

  displayInit();
  initPwmFan();
  displayShowBootStatus("Checking precision air sensors...", activeDeviceId.c_str(), 20);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(100000);

  sht4x.begin(Wire, 0x44);
  uint32_t serialNumber = 0;
  error = sht4x.serialNumber(serialNumber);
  if (error != 0) {
    Serial.print("SHT41 init error: ");
    errorToString(error, errorMessage, sizeof(errorMessage));
    Serial.println(errorMessage);
    sht41Available = false;
  } else {
    sht41Available = true;
    Serial.printf("SHT41 ready (Serial: 0x%08X)\n", serialNumber);
  }

  sps30.begin(Wire, SPS30_I2C_ADDR_69);
  sps30.stopMeasurement();
  error = sps30.startMeasurement(SPS30_OUTPUT_FORMAT_OUTPUT_FORMAT_FLOAT);
  if (error != 0) {
    Serial.print("SPS30 start error: ");
    errorToString(error, errorMessage, sizeof(errorMessage));
    Serial.println(errorMessage);
    sps30Available = false;
  } else {
    sps30Available = true;
    Serial.println("SPS30 ready.");
  }

  uint16_t sgp41Serial[3] = { 0, 0, 0 };
  if (sgp41GetSerialNumber(sgp41Serial)) {
    sgp41Available = true;
    sgp41Conditioning = true;
    sgp41ConditioningTicks = 0;
    sgp41HasSample = false;
    Serial.printf(
      "SGP41 ready (Serial: 0x%04X%04X%04X)%s\n",
      sgp41Serial[0],
      sgp41Serial[1],
      sgp41Serial[2],
      HAS_SENSIRION_GAS_INDEX
        ? " [Sensirion Gas Index Algorithm]"
        : " [Built-in adaptive baseline index]"
    );
  } else {
    sgp41Available = false;
    Serial.println("SGP41 not detected at I2C 0x59 (check SDA/SCL wiring). Continuing without SGP41.");
  }

  initSdCard();

  displayShowBootStatus("Connecting Wi-Fi & Cloud...", activeDeviceId.c_str(), 60);
  // Connect to saved Wi-Fi first; only start BLE provisioning if Wi-Fi is not yet
  // configured/connected so TLS (Firebase HTTPS) has full internal heap available.
  loadWifiCredentials();
  if (!connectSta(savedSsid, savedPass)) {
    startBleProvisioning();
  }

  // Trigger SPS30 fan cleaning after Wi-Fi/BLE init so connectSta() does not consume
  // the 12s purge + stabilization window before loop() begins reporting calibration.
  if (sps30Available) {
    displayShowBootStatus("Purging optical particle chamber...", "12s sensor calibration starting", 85);
    error = sps30.startFanCleaning();
    if (error != 0) {
      Serial.print("SPS30 fan cleaning warning: ");
      errorToString(error, errorMessage, sizeof(errorMessage));
      Serial.println(errorMessage);
      sps30Calibrating = false;
    } else {
      sps30Calibrating = true;
      sps30CalibrationEndMs = millis() + SPS30_CALIBRATION_MS;
      Serial.println("SPS30 fan cleaning started (10s spin + 2s stabilization = 12s)...");
    }
  }

  displayShowBootStatus("OxyNest Ready", activeDeviceId.c_str(), 100);
  delay(350);

  lastSampleMs = 0;
  lastDisplayRefreshMs = 0;
  displayUpdate(lastSnapshot, buildDisplaySystemState());
  Serial.println("Setup complete. Entering main loop...");
}

void loop() {
  checkWifiResetButton();
  handlePendingBleProvision();
  ensureWifiConnected();
  tickSgp41();
  updateFanRpm();

  DisplaySystemState sysState = buildDisplaySystemState();

  unsigned long now = millis();
  if (noticeClearAtMs != 0 && now >= noticeClearAtMs) {
    noticeClearAtMs = 0;
    displaySetNotice(WiFi.status() == WL_CONNECTED ? "Cloud sync ON" : (bleAdvertising ? "BLE pairing..." : "Local only"));
    displayUpdate(lastSnapshot, buildDisplaySystemState());
  }

  if (WiFi.status() == WL_CONNECTED && (now - lastControlPollMs >= CONTROL_POLL_INTERVAL_MS || lastControlPollMs == 0)) {
    lastControlPollMs = now;
    fetchControlFromFirebase();
  }

  if ((sps30Calibrating || sgp41Conditioning) && (now - lastDisplayRefreshMs >= 1000)) {
    lastDisplayRefreshMs = now;
    if (sps30Calibrating && now >= sps30CalibrationEndMs) {
      sps30Calibrating = false;
      sysState = buildDisplaySystemState();
    }
    displayUpdate(lastSnapshot, sysState);
  }

  if (now - lastSampleMs < SAMPLE_INTERVAL_MS && lastSampleMs != 0) {
    delay(20);
    return;
  }
  lastSampleMs = now;

  SensorSnapshot snapshot = readAllSensors();
  lastSnapshot = snapshot;
  hasSensorSnapshot = true;
  updatePurifierStage(lastSnapshot);
  Serial.printf("Fan: %s | %u%% PWM | %u RPM\n", purifierStageLabel.c_str(), purifierFanDutyPct, purifierFanRpm);
  if (noticeClearAtMs == 0) {
    displaySetNotice(WiFi.status() == WL_CONNECTED ? "Cloud sync ON" : (bleAdvertising ? "BLE pairing..." : "Local only"));
  }
  lastDisplayRefreshMs = now;
  displayUpdate(lastSnapshot, buildDisplaySystemState());
  String isoUtc = getIsoUtcTimestamp();

  // Log completed readings to SD card once calibration completes
  if (!sps30Calibrating) {
    logToSdCard(snapshot, now, isoUtc);
  }

  if (WiFi.status() == WL_CONNECTED) {
    String livePayload = buildLivePayload(snapshot, now, isoUtc);
    sendToFirebase("PUT", "/devices/" + activeDeviceId + "/live", livePayload);

    if (!sps30Calibrating && (now - lastHistoryMs >= HISTORY_INTERVAL_MS || lastHistoryMs == 0)) {
      lastHistoryMs = now;
      sendToFirebase("POST", "/devices/" + activeDeviceId + "/history", livePayload);
    }
  } else {
    Serial.printf(
      "Firebase skipped: Wi-Fi not connected (status=%d, savedSsid=%s, ble=%s).\n",
      static_cast<int>(WiFi.status()),
      savedSsid.isEmpty() ? "<empty>" : savedSsid.c_str(),
      bleAdvertising ? "advertising" : "off"
    );
  }

  Serial.println("--------------------------------------------------");
}
