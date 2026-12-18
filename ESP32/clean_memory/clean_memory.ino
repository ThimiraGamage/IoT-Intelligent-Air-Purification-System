/*
 * AERIS / ESP32 Full Memory Cleaner Utility
 * -----------------------------------------
 * Standalone sketch to wipe persistent runtime memory on an ESP32 before
 * re-provisioning or handing off hardware:
 *   1. Saved Wi-Fi STA/AP credentials & SDK config (WiFi + esp_wifi_restore)
 *   2. Entire NVS flash partition (all Preferences namespaces such as
 *      "aeris-wifi", BLE bonding/pairing keys, and cached calibration entries)
 *   3. SPIFFS / LittleFS data partition (if present in the partition table)
 *   4. Legacy "eeprom" data partition (if present in the partition table)
 *   5. Core dump partition (if present in the partition table)
 *   6. Optional: SD card log file (/air_quality_log.csv) when CLEAN_SD_LOG = true
 *
 * Usage:
 *   1. Open this sketch in Arduino IDE (ESP32 board selected).
 *   2. Upload and open Serial Monitor at 115200 baud.
 *   3. Wait for "MEMORY CLEAN COMPLETE", then flash ESP32/main_code/main_code.ino.
 *
 * Note: Flash firmware itself (the uploaded sketch) stays intact, and if
 * secrets.h defines hardcoded WIFI_SSID/WIFI_PASSWORD values, main_code.ino
 * will still fall back to them when NVS is empty.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <nvs_flash.h>
#include <esp_partition.h>

// Set to true if you also want to remove /air_quality_log.csv from the microSD card
#define CLEAN_SD_LOG false

#if CLEAN_SD_LOG
#include <SPI.h>
#include <SD.h>
#define SD_CS_PIN 5
#define SD_LOG_PATH "/air_quality_log.csv"
#endif

static void printStatus(const char* label, esp_err_t err) {
  Serial.print("  - ");
  Serial.print(label);
  Serial.print(": ");
  if (err == ESP_OK) {
    Serial.println("OK");
  } else {
    Serial.print("FAILED (");
    Serial.print(esp_err_to_name(err));
    Serial.println(")");
  }
}

static void eraseDataPartitionIfPresent(
  esp_partition_subtype_t subtype,
  const char* partitionLabel,
  const char* friendlyName
) {
  const esp_partition_t* part =
    esp_partition_find_first(ESP_PARTITION_TYPE_DATA, subtype, partitionLabel);

  Serial.print("  - ");
  Serial.print(friendlyName);
  Serial.print(": ");

  if (part == nullptr) {
    Serial.println("SKIP (no partition in table)");
    return;
  }

  esp_err_t err = esp_partition_erase_range(part, 0, part->size);
  if (err == ESP_OK) {
    Serial.print("ERASED (");
    Serial.print(part->size / 1024);
    Serial.println(" KB)");
  } else {
    Serial.print("FAILED (");
    Serial.print(esp_err_to_name(err));
    Serial.println(")");
  }
}

void setup() {
  Serial.begin(115200);
  delay(2000); // Give Serial Monitor time to attach after reset

  Serial.println();
  Serial.println("=========================================");
  Serial.println("  ESP32 FULL MEMORY CLEANER (AERIS)");
  Serial.println("=========================================");

#ifdef LED_BUILTIN
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);
#endif

  // 1. Reset Wi-Fi driver config & stored STA credentials
  Serial.println("[1/5] Clearing Wi-Fi configuration...");
  WiFi.mode(WIFI_STA);
  delay(100);
  WiFi.disconnect(true, true);
  esp_err_t wifiErr = esp_wifi_restore();
  WiFi.mode(WIFI_OFF);
  printStatus("esp_wifi_restore()", wifiErr);

  // 2. Erase entire NVS partition (all Preferences namespaces, BLE bonds, Wi-Fi NVS)
  Serial.println("[2/5] Erasing entire NVS partition (Preferences + BLE bonds)...");
  esp_err_t nvsDeinitErr = nvs_flash_deinit();
  if (nvsDeinitErr != ESP_OK && nvsDeinitErr != ESP_ERR_NVS_NOT_INITIALIZED) {
    printStatus("nvs_flash_deinit()", nvsDeinitErr);
  }
  esp_err_t nvsEraseErr = nvs_flash_erase();
  printStatus("nvs_flash_erase()", nvsEraseErr);
  esp_err_t nvsInitErr = nvs_flash_init();
  printStatus("nvs_flash_init()", nvsInitErr);

  // 3. Erase SPIFFS / LittleFS data partition if present
  Serial.println("[3/5] Checking SPIFFS / LittleFS partition...");
  eraseDataPartitionIfPresent(
    ESP_PARTITION_SUBTYPE_DATA_SPIFFS,
    nullptr,
    "SPIFFS / LittleFS"
  );

  // 4. Erase legacy EEPROM & Core Dump data partitions if present
  Serial.println("[4/5] Checking legacy EEPROM & Core Dump partitions...");
  eraseDataPartitionIfPresent(
    ESP_PARTITION_SUBTYPE_ANY,
    "eeprom",
    "Legacy EEPROM partition"
  );
  eraseDataPartitionIfPresent(
    ESP_PARTITION_SUBTYPE_DATA_COREDUMP,
    nullptr,
    "Core Dump partition"
  );

  // 5. Optional microSD log file cleanup
  Serial.println("[5/5] Checking microSD log cleanup...");
#if CLEAN_SD_LOG
  if (SD.begin(SD_CS_PIN)) {
    if (SD.exists(SD_LOG_PATH)) {
      bool removed = SD.remove(SD_LOG_PATH);
      Serial.println(removed ? "  - Removed /air_quality_log.csv: OK"
                             : "  - Remove /air_quality_log.csv: FAILED");
    } else {
      Serial.println("  - /air_quality_log.csv not present: SKIP");
    }
    SD.end();
  } else {
    Serial.println("  - SD card not detected: SKIP");
  }
#else
  Serial.println("  - SD cleanup disabled (set CLEAN_SD_LOG true to delete logs)");
#endif

  Serial.println("-----------------------------------------");
  Serial.println("MEMORY CLEAN COMPLETE.");
  Serial.println("Free heap: " + String(ESP.getFreeHeap()) + " bytes");
  Serial.println("You can now upload your main firmware sketch.");
  Serial.println("=========================================");
}

void loop() {
#ifdef LED_BUILTIN
  // Slow blink indicates cleanup finished cleanly
  digitalWrite(LED_BUILTIN, LOW);
  delay(500);
  digitalWrite(LED_BUILTIN, HIGH);
  delay(500);
#else
  delay(1000);
#endif
}
