#pragma once

#include <Arduino.h>
#include <SPI.h>
#include <math.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <Fonts/FreeSans9pt7b.h>
#include <Fonts/FreeSansBold9pt7b.h>
#include <Fonts/FreeSansBold12pt7b.h>
#include <Fonts/FreeSansBold18pt7b.h>

// ============================================================================
// KMRTM28028-SPI (2.8" 240x320 ILI9341) Commercial Display UI on HSPI (No Touch)
// Touch pins (T_CLK, T_CS, T_DIN, T_OUT, T_IRQ) and SDO(MISO) are not needed.
// Dedicated HSPI bus avoids all conflicts with:
//   - I2C sensors (SHT41 / SPS30 / SGP41): SDA=GPIO21, SCL=GPIO22
//   - VSPI SD card logger: SCK=GPIO18, MISO=GPIO19, MOSI=GPIO23, CS=GPIO5
//   - BOOT / Wi-Fi reset button: GPIO0
// ============================================================================
#define TFT_CS_PIN      33   // Display CS
#define TFT_DC_PIN      32   // Display D/C
#define TFT_RST_PIN     4    // Display RESET
#define TFT_MOSI_PIN    13   // Display SDI(MOSI)
#define TFT_SCK_PIN     14   // Display SCK
#define TFT_LED_PIN     27   // Display LED backlight (PWM/on-off via onboard Q1)

#define TFT_ROTATION    1    // Landscape 320x240

struct DisplaySystemState {
  const char* deviceId;
  bool wifiConnected;
  const char* wifiSsid;
  const char* ipAddress;
  bool bleAdvertising;
  const char* bleName;
  bool sht41Ok;
  bool sps30Ok;
  bool sgp41Ok;
  bool sdCardReady;
  bool sps30Calibrating;
  unsigned long calRemainingSec;
  bool sgp41Conditioning;
  bool hasSnapshot;
  bool purifierPower;
  const char* purifierMode;
  uint8_t fanSpeed;
  const char* stageLabel;
  bool uvOn;
  bool aromaOn;
  bool childLockOn;
  uint8_t brightness;
};

// --- OxyNest Commercial Flagship Palette (RGB565) ---
static const uint16_t COL_BG          = 0x0862; // Deep obsidian (#070E13)
static const uint16_t COL_PANEL       = 0x10E4; // Elevated graphite (#101B24)
static const uint16_t COL_PANEL_ALT   = 0x0C83; // Header / footer bar (#0B141B)
static const uint16_t COL_BORDER      = 0x21C9; // Crisp slate hairline (#1D384B)
static const uint16_t COL_TRACK       = 0x1926; // Arc / progress track (#192530)
static const uint16_t COL_TEXT        = 0xFFFF; // Pure white primary text
static const uint16_t COL_MUTED       = 0x8CD5; // Soft slate-gray (#8B9AA9)

static const uint16_t COL_BRAND       = 0x26AE; // OxyNest emerald mint (#24D673)
static const uint16_t COL_CYAN        = 0x363E; // Sky cyan (#34C7F4)
static const uint16_t COL_GOOD        = 0x2E8D; // Good emerald (#2BD16B)
static const uint16_t COL_MOD         = 0xFD84; // Moderate amber (#FDB022)
static const uint16_t COL_USG         = 0xFA84; // USG orange (#F97316)
static const uint16_t COL_UNHEALTHY   = 0xF228; // Unhealthy coral red (#EF4444)
static const uint16_t COL_VERY_UNHLTH = 0xA33E; // Very unhealthy purple (#A855F7)
static const uint16_t COL_HAZARDOUS   = 0x9889; // Hazardous rose (#991B4B)

static SPIClass tftSpi(HSPI);
// Constructor order for SPIClass* overload: (&spi, dc, cs, rst)
static Adafruit_ILI9341 tft(&tftSpi, TFT_DC_PIN, TFT_CS_PIN, TFT_RST_PIN);

static bool displayInitialized = false;
static bool dashboardNeedsClear = true;
static char lastStatusMsg[48] = "";
static int lastBootProgress = 0;
static int cachedBrightness = -1;

// Independent sub-region dirty-check caches (zero full-card redraws!)
static int cachedHeaderWifi = -1;
static int cachedHeaderBle = -1;
static int cachedHeaderSd = -1;
static int cachedHeaderPower = -1;
static char cachedHeaderMode[12] = "";

struct HeroArcCache {
  bool valid;
  char aqiStr[16];
  char badgeStr[20];
  uint16_t accent;
  int endDeg;
};
static HeroArcCache heroArcCache = { false, "", "", 0, 135 };

struct HeroStageCache {
  bool valid;
  char stageStr[20];
  uint8_t fanSpeed;
  uint16_t modeAccent;
};
static HeroStageCache heroStageCache = { false, "", 255, 0 };

struct HeroLinesCache {
  bool valid;
  char line1[24];
  char line2[24];
};
static HeroLinesCache heroLinesCache = { false, "", "" };

struct TileCache {
  bool shellDrawn;
  char val[16];
  char unit[20];
  char tag[8];
  uint16_t accent;
};
static TileCache tileCache[6] = {};

struct FooterCache {
  bool valid;
  char left[44];
  char right[28];
  uint16_t dotColor;
  bool uvOn;
  bool aromaOn;
  bool childLockOn;
};
static FooterCache footerCache = { false, "", "", 0, false, false, false };

// --- EPA 2024 Particulate AQI Helper (matches web-dashboard/src/utils/aqi.ts) ---
static int computeSubindex(float value, const float bp[][4], size_t count, float precision) {
  if (!isfinite(value) || value < 0.0f) return 0;
  float conc = floorf((value + 1e-5f) * precision) / precision;
  size_t idx = count - 1;
  for (size_t i = 0; i < count; i++) {
    if (conc <= bp[i][1]) {
      idx = i;
      break;
    }
  }
  float low = bp[idx][0];
  float high = bp[idx][1];
  float idxLow = bp[idx][2];
  float idxHigh = bp[idx][3];
  int aqi = static_cast<int>(lroundf(((idxHigh - idxLow) / (high - low)) * (conc - low) + idxLow));
  return constrain(aqi, 0, 500);
}

static int computeDisplayAqi(float pm25, float pm10) {
  static const float pm25Bp[6][4] = {
    { 0.0f,   9.0f,   0.0f,  50.0f },
    { 9.1f,   35.4f,  51.0f, 100.0f },
    { 35.5f,  55.4f,  101.0f,150.0f },
    { 55.5f,  125.4f, 151.0f,200.0f },
    { 125.5f, 225.4f, 201.0f,300.0f },
    { 225.5f, 325.4f, 301.0f,500.0f }
  };
  static const float pm10Bp[6][4] = {
    { 0.0f,   54.0f,  0.0f,  50.0f },
    { 55.0f,  154.0f, 51.0f, 100.0f },
    { 155.0f, 254.0f, 101.0f,150.0f },
    { 255.0f, 354.0f, 151.0f,200.0f },
    { 355.0f, 424.0f, 201.0f,300.0f },
    { 425.0f, 604.0f, 301.0f,500.0f }
  };
  int aqi25 = computeSubindex(pm25, pm25Bp, 6, 10.0f);
  int aqi10 = computeSubindex(pm10, pm10Bp, 6, 1.0f);
  return max(aqi25, aqi10);
}

static uint16_t getAqiColor(int aqi) {
  if (aqi <= 50)  return COL_GOOD;
  if (aqi <= 100) return COL_MOD;
  if (aqi <= 150) return COL_USG;
  if (aqi <= 200) return COL_UNHEALTHY;
  if (aqi <= 300) return COL_VERY_UNHLTH;
  return COL_HAZARDOUS;
}

static const char* getAqiLabel(int aqi) {
  if (aqi <= 50)  return "GOOD";
  if (aqi <= 100) return "MODERATE";
  if (aqi <= 150) return "SENSITIVE";
  if (aqi <= 200) return "UNHEALTHY";
  if (aqi <= 300) return "VERY BAD";
  return "HAZARD";
}

// --- Vector & Typography Helpers ---
static void drawCenteredText(
  const char* text,
  int16_t cx,
  int16_t cy,
  const GFXfont* font,
  uint8_t size,
  uint16_t color,
  uint16_t bg
) {
  tft.setFont(font);
  tft.setTextSize(font ? 1 : size);
  tft.setTextColor(color, bg);
  int16_t x1 = 0, y1 = 0;
  uint16_t w = 0, h = 0;
  tft.getTextBounds(text, 0, 0, &x1, &y1, &w, &h);
  tft.setCursor(cx - x1 - static_cast<int16_t>(w / 2), cy - y1 - static_cast<int16_t>(h / 2));
  tft.print(text);
  tft.setFont(nullptr);
}

// Smooth 3-degree step thick arc (1.8 px spacing at r=35 -> zero stray edge pixels)
static void drawThickArc(
  int16_t cx,
  int16_t cy,
  int16_t radius,
  int16_t thickness,
  int startDeg,
  int endDeg,
  uint16_t color
) {
  if (endDeg <= startDeg) return;
  const float step = 3.0f;
  int halfT = thickness / 2;
  for (float deg = static_cast<float>(startDeg); deg <= static_cast<float>(endDeg); deg += step) {
    float rad = deg * 0.0174532925f;
    int16_t px = cx + static_cast<int16_t>(lroundf(cosf(rad) * radius));
    int16_t py = cy + static_cast<int16_t>(lroundf(sinf(rad) * radius));
    tft.fillCircle(px, py, halfT, color);
  }
  // Ensure exact end cap
  float endRad = static_cast<float>(endDeg) * 0.0174532925f;
  tft.fillCircle(
    cx + static_cast<int16_t>(lroundf(cosf(endRad) * radius)),
    cy + static_cast<int16_t>(lroundf(sinf(endRad) * radius)),
    halfT,
    color
  );
}

static void drawWifiIcon(int16_t x, int16_t y, uint16_t color) {
  tft.fillCircle(x, y + 4, 1, color);
  tft.drawPixel(x - 2, y + 2, color);
  tft.drawPixel(x - 1, y + 1, color);
  tft.drawPixel(x,     y + 1, color);
  tft.drawPixel(x + 1, y + 1, color);
  tft.drawPixel(x + 2, y + 2, color);
  tft.drawPixel(x - 4, y, color);
  tft.drawPixel(x - 3, y - 1, color);
  tft.drawFastHLine(x - 2, y - 2, 5, color);
  tft.drawPixel(x + 3, y - 1, color);
  tft.drawPixel(x + 4, y, color);
}

static void applyBrightnessPercent(uint8_t pct) {
  uint8_t clamped = constrain(pct, 0, 100);
  if (cachedBrightness == clamped) return;
  cachedBrightness = clamped;
  pinMode(TFT_LED_PIN, OUTPUT);
  if (clamped == 0) {
    digitalWrite(TFT_LED_PIN, LOW);
  } else if (clamped >= 100) {
    digitalWrite(TFT_LED_PIN, HIGH);
  } else {
    analogWrite(TFT_LED_PIN, map(clamped, 1, 99, 18, 248));
  }
}

static void fadeInBacklight() {
  pinMode(TFT_LED_PIN, OUTPUT);
  analogWrite(TFT_LED_PIN, 0);
  for (int b = 0; b <= 240; b += 16) {
    analogWrite(TFT_LED_PIN, b);
    delay(16);
  }
  digitalWrite(TFT_LED_PIN, HIGH);
  cachedBrightness = 100;
}

static void drawRoundedCard(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t fill, uint16_t border) {
  tft.fillRoundRect(x, y, w, h, 8, fill);
  tft.drawRoundRect(x, y, w, h, 8, border);
}

static uint16_t getModeColor(bool power, const char* mode) {
  if (!power) return COL_MUTED;
  if (!mode) return COL_BRAND;
  if (strcmp(mode, "turbo") == 0) return COL_UNHEALTHY;
  if (strcmp(mode, "sleep") == 0) return COL_VERY_UNHLTH;
  if (strcmp(mode, "eco") == 0) return COL_GOOD;
  if (strcmp(mode, "manual") == 0) return COL_CYAN;
  return COL_BRAND;
}

static void formatModePillText(bool power, const char* mode, char* out, size_t outSize) {
  if (!power) {
    snprintf(out, outSize, "OFF");
    return;
  }
  if (!mode || !mode[0]) {
    snprintf(out, outSize, "AUTO");
    return;
  }
  size_t i = 0;
  for (; i + 1 < outSize && mode[i] != '\0'; i++) {
    char c = mode[i];
    if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
    out[i] = c;
  }
  out[i] = '\0';
}

// --- Sub-Region Header Updates (zero full-bar repaint on change!) ---
static void drawStatusBanner(const DisplaySystemState& sys, bool force) {
  int wState = sys.wifiConnected ? 1 : 0;
  int bState = sys.bleAdvertising ? 1 : 0;
  int sState = sys.sdCardReady ? 1 : 0;
  int pState = sys.purifierPower ? 1 : 0;
  char modeText[12];
  formatModePillText(sys.purifierPower, sys.purifierMode, modeText, sizeof(modeText));

  if (force) {
    tft.fillRect(0, 0, 320, 28, COL_PANEL_ALT);
    tft.drawFastHLine(0, 28, 320, COL_BORDER);

    uint16_t liveCol = (sys.hasSnapshot && (sys.sps30Ok || sys.sht41Ok)) ? COL_BRAND : COL_CYAN;
    tft.fillCircle(12, 14, 4, liveCol);

    tft.setFont(&FreeSansBold9pt7b);
    tft.setTextSize(1);
    tft.setTextColor(COL_TEXT, COL_PANEL_ALT);
    tft.setCursor(21, 20);
    tft.print("OxyNest");
    tft.setTextColor(COL_BRAND, COL_PANEL_ALT);
    tft.print(".");
    tft.setFont(nullptr);
  }

  // 1) Mode Pill (x=104..174)
  if (force || pState != cachedHeaderPower || strcmp(modeText, cachedHeaderMode) != 0) {
    cachedHeaderPower = pState;
    strncpy(cachedHeaderMode, modeText, sizeof(cachedHeaderMode) - 1);
    cachedHeaderMode[sizeof(cachedHeaderMode) - 1] = '\0';

    uint16_t modeCol = getModeColor(sys.purifierPower, sys.purifierMode);
    tft.fillRoundRect(104, 5, 70, 18, 5, modeCol);
    uint16_t modeTextCol = (modeCol == COL_MOD || modeCol == COL_CYAN || modeCol == COL_GOOD || modeCol == COL_BRAND) ? COL_BG : COL_TEXT;
    drawCenteredText(modeText, 139, 13, nullptr, 1, modeTextCol, modeCol);
  }

  // 2) Network Pill (x=180..260)
  if (force || wState != cachedHeaderWifi || bState != cachedHeaderBle) {
    cachedHeaderWifi = wState;
    cachedHeaderBle = bState;

    uint16_t netCol = sys.wifiConnected ? COL_GOOD : (sys.bleAdvertising ? COL_CYAN : COL_MOD);
    tft.fillRoundRect(180, 5, 80, 18, 5, COL_PANEL);
    tft.drawRoundRect(180, 5, 80, 18, 5, netCol);
    tft.setFont(nullptr);
    tft.setTextSize(1);
    if (sys.wifiConnected) {
      drawWifiIcon(192, 14, netCol);
      tft.setTextColor(COL_TEXT, COL_PANEL);
      tft.setCursor(202, 10);
      tft.print("Wi-Fi OK");
    } else if (sys.bleAdvertising) {
      tft.fillCircle(190, 14, 3, COL_CYAN);
      tft.setTextColor(COL_CYAN, COL_PANEL);
      tft.setCursor(198, 10);
      tft.print("BLE SETUP");
    } else {
      tft.fillCircle(190, 14, 3, COL_MOD);
      tft.setTextColor(COL_MOD, COL_PANEL);
      tft.setCursor(200, 10);
      tft.print("OFFLINE");
    }
  }

  // 3) SD Pill (x=265..312)
  if (force || sState != cachedHeaderSd) {
    cachedHeaderSd = sState;
    uint16_t sdCol = sys.sdCardReady ? COL_GOOD : COL_BORDER;
    tft.fillRoundRect(265, 5, 47, 18, 5, COL_PANEL);
    tft.drawRoundRect(265, 5, 47, 18, 5, sdCol);
    tft.setFont(nullptr);
    tft.setTextSize(1);
    tft.setTextColor(sys.sdCardReady ? COL_TEXT : COL_MUTED, COL_PANEL);
    tft.setCursor(273, 10);
    tft.print(sys.sdCardReady ? "SD OK" : "NO SD");
  }
}

// --- Sub-Region Hero Card Updates (Zero Full-Card Wipe!) ---
static void drawHeroCard(const SensorSnapshot& s, const DisplaySystemState& sys, bool force) {
  const int16_t hx = 8, hy = 34, hw = 126, hh = 174;
  const int16_t cx = hx + hw / 2;
  const int16_t cy = hy + 54;

  // Sub-region 0: Static Card Shell (drawn ONCE)
  if (force) {
    drawRoundedCard(hx, hy, hw, hh, COL_PANEL, COL_BORDER);
    drawCenteredText("EPA AIR QUALITY", cx, hy + 10, nullptr, 1, COL_MUTED, COL_PANEL);
    drawThickArc(cx, cy, 35, 6, 135, 405, COL_TRACK);
    tft.drawFastHLine(hx + 10, hy + 109, hw - 20, COL_BORDER);
  }

  // Sub-region 1: Radial AQI Arc + Numeral + Badge
  char aqiStr[16] = "--";
  char badgeStr[20] = "NO DATA";
  uint16_t accent = COL_BORDER;
  int endDeg = 135;

  if (sys.sps30Calibrating) {
    snprintf(aqiStr, sizeof(aqiStr), "CAL");
    snprintf(badgeStr, sizeof(badgeStr), "PURGE %lus", sys.calRemainingSec);
    accent = COL_CYAN;
    unsigned long elapsed = (sys.calRemainingSec <= 12) ? (12 - sys.calRemainingSec) : 0;
    endDeg = 135 + static_cast<int>((elapsed * 270) / 12);
  } else if (sys.hasSnapshot && s.sps30Ok) {
    int aqi = computeDisplayAqi(s.correctedPm25, s.correctedPm10);
    snprintf(aqiStr, sizeof(aqiStr), "%d", aqi);
    snprintf(badgeStr, sizeof(badgeStr), "%s", getAqiLabel(aqi));
    accent = getAqiColor(aqi);
    int capped = constrain(aqi, 0, 300);
    endDeg = 135 + max(14, (capped * 270) / 300);
  }

  bool arcChanged = force || !heroArcCache.valid || heroArcCache.endDeg != endDeg || heroArcCache.accent != accent;
  bool numChanged = force || !heroArcCache.valid || strcmp(heroArcCache.aqiStr, aqiStr) != 0;
  bool badgeChanged = force || !heroArcCache.valid || strcmp(heroArcCache.badgeStr, badgeStr) != 0 || heroArcCache.accent != accent;

  if (arcChanged) {
    if (!force && heroArcCache.valid && heroArcCache.accent == accent && endDeg > heroArcCache.endDeg) {
      // Incremental forward sweep only (ultra-fast!)
      drawThickArc(cx, cy, 35, 6, heroArcCache.endDeg, endDeg, accent);
    } else {
      if (!force) {
        // Erase any stray edge pixels from prior arc (e.g. cyan calibration sweep) before repainting track
        if (heroArcCache.valid && heroArcCache.endDeg > 135) {
          drawThickArc(cx, cy, 35, 8, 135, heroArcCache.endDeg, COL_PANEL);
        }
        drawThickArc(cx, cy, 35, 6, 135, 405, COL_TRACK);
      }
      if (endDeg > 135) {
        drawThickArc(cx, cy, 35, 6, 135, endDeg, accent);
      }
    }
  }

  if (numChanged) {
    tft.fillCircle(cx, cy, 28, COL_PANEL);
    const GFXfont* aqiFont = (strlen(aqiStr) >= 3) ? &FreeSansBold12pt7b : &FreeSansBold18pt7b;
    drawCenteredText(aqiStr, cx, cy - 2, aqiFont, 1, COL_TEXT, COL_PANEL);
  }

  if (badgeChanged) {
    tft.fillRect(hx + 6, hy + 87, hw - 12, 17, COL_PANEL);
    int16_t badgeW = static_cast<int16_t>(strlen(badgeStr) * 6 + 14);
    badgeW = constrain(badgeW, 56, hw - 16);
    tft.fillRoundRect(cx - badgeW / 2, hy + 88, badgeW, 15, 4, accent);
    uint16_t badgeTextCol = (accent == COL_MOD || accent == COL_CYAN || accent == COL_GOOD || accent == COL_BRAND) ? COL_BG : COL_TEXT;
    drawCenteredText(badgeStr, cx, hy + 95, nullptr, 1, badgeTextCol, accent);
  }

  if (arcChanged || numChanged || badgeChanged) {
    heroArcCache.valid = true;
    strncpy(heroArcCache.aqiStr, aqiStr, sizeof(heroArcCache.aqiStr) - 1);
    strncpy(heroArcCache.badgeStr, badgeStr, sizeof(heroArcCache.badgeStr) - 1);
    heroArcCache.accent = accent;
    heroArcCache.endDeg = endDeg;
  }

  // Sub-region 2: Purifier Mode Stage Label + 5-Segment Fan Speed Bar
  uint8_t fanSpeed = sys.purifierPower ? constrain(sys.fanSpeed, 1, 5) : 0;
  uint16_t modeAccent = getModeColor(sys.purifierPower, sys.purifierMode);
  if (sys.purifierPower && (!sys.purifierMode || strcmp(sys.purifierMode, "auto") == 0)) {
    if (fanSpeed >= 5) modeAccent = COL_UNHEALTHY;
    else if (fanSpeed >= 3) modeAccent = COL_USG;
    else if (fanSpeed == 2) modeAccent = COL_MOD;
    else modeAccent = COL_BRAND;
  }

  char stageStr[20] = "STANDBY";
  if (sys.stageLabel && sys.stageLabel[0]) {
    snprintf(stageStr, sizeof(stageStr), "%s", sys.stageLabel);
  }

  if (
    force ||
    !heroStageCache.valid ||
    strcmp(heroStageCache.stageStr, stageStr) != 0 ||
    heroStageCache.fanSpeed != fanSpeed ||
    heroStageCache.modeAccent != modeAccent
  ) {
    heroStageCache.valid = true;
    strncpy(heroStageCache.stageStr, stageStr, sizeof(heroStageCache.stageStr) - 1);
    heroStageCache.fanSpeed = fanSpeed;
    heroStageCache.modeAccent = modeAccent;

    tft.fillRect(hx + 6, hy + 112, hw - 12, 24, COL_PANEL);
    drawCenteredText(stageStr, cx, hy + 118, nullptr, 1, modeAccent, COL_PANEL);

    const int16_t barStartX = hx + 12;
    const int16_t barY = hy + 127;
    for (uint8_t seg = 0; seg < 5; seg++) {
      int16_t sx = barStartX + seg * 21;
      if (seg < fanSpeed) {
        tft.fillRoundRect(sx, barY, 18, 7, 2, modeAccent);
      } else {
        tft.fillRoundRect(sx, barY, 18, 7, 2, COL_TRACK);
        tft.drawRoundRect(sx, barY, 18, 7, 2, COL_BORDER);
      }
    }
  }

  // Sub-region 3: Bottom Precision Readouts (in-place padded overwrite, zero flash!)
  char line1[24], line2[24];
  if (sys.sps30Calibrating) {
    snprintf(line1, sizeof(line1), "%-18s", "PM1:CAL  TPS:CAL");
    char tmp[24];
    snprintf(tmp, sizeof(tmp), "Fan Purge %lus", sys.calRemainingSec);
    snprintf(line2, sizeof(line2), "%-18s", tmp);
  } else if (sys.hasSnapshot && s.sps30Ok) {
    float div = (s.growthFactor > 1.01f) ? s.growthFactor : 1.0f;
    char tmp1[24], tmp2[24];
    snprintf(tmp1, sizeof(tmp1), "PM1:%.1f TPS:%.2f", s.mc1p0 / div, s.typicalParticleSize);
    snprintf(line1, sizeof(line1), "%-18s", tmp1);
    if (s.growthFactor > 1.01f) {
      snprintf(tmp2, sizeof(tmp2), "RH GF: %.2fx", s.growthFactor);
    } else {
      snprintf(tmp2, sizeof(tmp2), "EPA 2024 Live");
    }
    snprintf(line2, sizeof(line2), "%-18s", tmp2);
  } else {
    snprintf(line1, sizeof(line1), "%-18s", "PM1:--   TPS:--");
    snprintf(line2, sizeof(line2), "%-18s", "Waiting PM...");
  }

  if (force || !heroLinesCache.valid || strcmp(heroLinesCache.line1, line1) != 0) {
    strncpy(heroLinesCache.line1, line1, sizeof(heroLinesCache.line1) - 1);
    tft.setFont(nullptr);
    tft.setTextSize(1);
    tft.setTextColor(COL_TEXT, COL_PANEL);
    tft.setCursor(hx + 10, hy + 143);
    tft.print(line1);
  }
  if (force || !heroLinesCache.valid || strcmp(heroLinesCache.line2, line2) != 0) {
    strncpy(heroLinesCache.line2, line2, sizeof(heroLinesCache.line2) - 1);
    tft.setFont(nullptr);
    tft.setTextSize(1);
    tft.setTextColor(COL_MUTED, COL_PANEL);
    tft.setCursor(hx + 10, hy + 157);
    tft.print(line2);
  }
  heroLinesCache.valid = true;
}

// --- Sub-Region Metric Card Updates (Zero Full-Card Wipe!) ---
static void drawModernTile(
  uint8_t idx,
  int16_t x,
  int16_t y,
  int16_t w,
  int16_t h,
  const char* title,
  const char* valueStr,
  const char* unitStr,
  uint16_t accent,
  const char* tagStr,
  bool force
) {
  const char* safeTag = (tagStr && tagStr[0]) ? tagStr : "";
  const char* safeUnit = (unitStr && unitStr[0]) ? unitStr : "";
  TileCache& cache = tileCache[idx];

  bool drawShell = force || !cache.shellDrawn;
  bool accentChanged = drawShell || cache.accent != accent;
  bool tagChanged = drawShell || strcmp(cache.tag, safeTag) != 0 || accentChanged;
  bool valChanged = drawShell || strcmp(cache.val, valueStr) != 0;
  bool unitChanged = drawShell || strcmp(cache.unit, safeUnit) != 0;

  if (drawShell) {
    drawRoundedCard(x, y, w, h, COL_PANEL, COL_BORDER);
    tft.setFont(nullptr);
    tft.setTextSize(1);
    tft.setTextColor(COL_MUTED, COL_PANEL);
    tft.setCursor(x + 11, y + 6);
    tft.print(title);
    cache.shellDrawn = true;
  }

  if (accentChanged) {
    tft.fillRoundRect(x + 3, y + 8, 3, h - 16, 1, accent);
    cache.accent = accent;
  }

  if (tagChanged) {
    tft.fillRect(x + w - 34, y + 4, 30, 12, COL_PANEL);
    if (safeTag[0] != '\0') {
      int16_t tagW = static_cast<int16_t>(strlen(safeTag) * 6 + 6);
      tft.fillRoundRect(x + w - tagW - 5, y + 4, tagW, 12, 3, accent);
      uint16_t tagText = (accent == COL_MOD || accent == COL_CYAN || accent == COL_GOOD || accent == COL_BRAND) ? COL_BG : COL_TEXT;
      tft.setFont(nullptr);
      tft.setTextSize(1);
      tft.setTextColor(tagText, accent);
      tft.setCursor(x + w - tagW - 2, y + 6);
      tft.print(safeTag);
    }
    strncpy(cache.tag, safeTag, sizeof(cache.tag) - 1);
  }

  if (valChanged) {
    tft.fillRect(x + 9, y + 17, w - 13, 24, COL_PANEL);
    const GFXfont* numFont = &FreeSansBold12pt7b;
    tft.setFont(numFont);
    tft.setTextSize(1);
    int16_t bx = 0, by = 0;
    uint16_t bw = 0, bh = 0;
    tft.getTextBounds(valueStr, 0, 0, &bx, &by, &bw, &bh);
    if (bw > static_cast<uint16_t>(w - 16)) {
      numFont = &FreeSansBold9pt7b;
      tft.setFont(numFont);
      tft.getTextBounds(valueStr, 0, 0, &bx, &by, &bw, &bh);
    }
    tft.setTextColor(COL_TEXT, COL_PANEL);
    tft.setCursor(x + 11 - bx, y + 36);
    tft.print(valueStr);
    tft.setFont(nullptr);
    strncpy(cache.val, valueStr, sizeof(cache.val) - 1);
  }

  if (unitChanged) {
    tft.fillRect(x + 10, y + h - 12, w - 14, 9, COL_PANEL);
    if (safeUnit[0] != '\0') {
      tft.setFont(nullptr);
      tft.setTextSize(1);
      tft.setTextColor(COL_MUTED, COL_PANEL);
      tft.setCursor(x + 11, y + h - 11);
      tft.print(safeUnit);
    }
    strncpy(cache.unit, safeUnit, sizeof(cache.unit) - 1);
  }
}

static void drawBottomFooter(const DisplaySystemState& sys, bool force) {
  char left[44] = "";
  char right[28] = "";
  uint16_t dotCol = COL_MUTED;

  const char* devId = (sys.deviceId && sys.deviceId[0]) ? sys.deviceId : "AERIS";
  snprintf(right, sizeof(right), "%s", devId);

  bool hasActiveNotice = (
    lastStatusMsg[0] != '\0' &&
    strcmp(lastStatusMsg, "Cloud sync ON") != 0 &&
    strcmp(lastStatusMsg, "BLE pairing...") != 0 &&
    strcmp(lastStatusMsg, "Local only") != 0
  );

  if (hasActiveNotice) {
    snprintf(left, sizeof(left), "%s", lastStatusMsg);
    dotCol = COL_CYAN;
  } else if (sys.wifiConnected) {
    const char* ip = (sys.ipAddress && sys.ipAddress[0]) ? sys.ipAddress : "0.0.0.0";
    snprintf(left, sizeof(left), "Sync %s", ip);
    dotCol = COL_BRAND;
  } else if (sys.bleAdvertising) {
    const char* ble = (sys.bleName && sys.bleName[0]) ? sys.bleName : "Aeris";
    snprintf(left, sizeof(left), "BLE %s", ble);
    dotCol = COL_CYAN;
  } else {
    snprintf(left, sizeof(left), "Local Monitoring");
    dotCol = COL_MOD;
  }

  if (
    !force &&
    footerCache.valid &&
    strcmp(footerCache.left, left) == 0 &&
    strcmp(footerCache.right, right) == 0 &&
    footerCache.dotColor == dotCol &&
    footerCache.uvOn == sys.uvOn &&
    footerCache.aromaOn == sys.aromaOn &&
    footerCache.childLockOn == sys.childLockOn
  ) {
    return;
  }

  footerCache.valid = true;
  strncpy(footerCache.left, left, sizeof(footerCache.left) - 1);
  strncpy(footerCache.right, right, sizeof(footerCache.right) - 1);
  footerCache.dotColor = dotCol;
  footerCache.uvOn = sys.uvOn;
  footerCache.aromaOn = sys.aromaOn;
  footerCache.childLockOn = sys.childLockOn;

  tft.fillRect(0, 215, 320, 25, COL_PANEL_ALT);
  tft.drawFastHLine(0, 214, 320, COL_BORDER);
  tft.fillCircle(12, 227, 3, dotCol);

  tft.setFont(nullptr);
  tft.setTextSize(1);
  tft.setTextColor(hasActiveNotice ? COL_CYAN : COL_TEXT, COL_PANEL_ALT);
  tft.setCursor(20, 223);
  tft.print(left);

  // Compact active feature pills on the right (UV / ARM / LCK) or Purifier ID
  int16_t rx = 312;
  if (sys.uvOn || sys.aromaOn || sys.childLockOn) {
    if (sys.childLockOn) {
      rx -= 28;
      tft.fillRoundRect(rx, 220, 26, 14, 3, COL_MOD);
      drawCenteredText("LCK", rx + 13, 226, nullptr, 1, COL_BG, COL_MOD);
      rx -= 4;
    }
    if (sys.aromaOn) {
      rx -= 28;
      tft.fillRoundRect(rx, 220, 26, 14, 3, COL_BRAND);
      drawCenteredText("ARM", rx + 13, 226, nullptr, 1, COL_BG, COL_BRAND);
      rx -= 4;
    }
    if (sys.uvOn) {
      rx -= 24;
      tft.fillRoundRect(rx, 220, 22, 14, 3, COL_VERY_UNHLTH);
      drawCenteredText("UV", rx + 11, 226, nullptr, 1, COL_TEXT, COL_VERY_UNHLTH);
      rx -= 4;
    }
  } else {
    int16_t rw = static_cast<int16_t>(strlen(right) * 6);
    tft.setTextColor(COL_MUTED, COL_PANEL_ALT);
    tft.setCursor(312 - rw, 223);
    tft.print(right);
  }
}

static void renderDashboard(const SensorSnapshot& s, const DisplaySystemState& sys) {
  if (!displayInitialized) return;

  applyBrightnessPercent(sys.brightness);

  bool forceAll = dashboardNeedsClear;
  if (dashboardNeedsClear) {
    tft.fillRect(0, 29, 320, 185, COL_BG);
    dashboardNeedsClear = false;
  }

  drawStatusBanner(sys, forceAll);
  drawHeroCard(s, sys, forceAll);

  char vPm25[16] = "--", vPm10[16] = "--";
  char vTvoc[16] = "--", vNox[16] = "--";
  char vTemp[16] = "--", vHum[16] = "--";
  char vocUnit[20] = "WELL ug/m3";

  const char* pmTag = nullptr;
  uint16_t pmAccent = COL_BORDER;
  uint16_t gasAccent = COL_BORDER;
  uint16_t tempAccent = COL_BORDER;
  uint16_t humAccent = COL_BORDER;

  if (sys.sps30Calibrating) {
    snprintf(vPm25, sizeof(vPm25), "CAL");
    snprintf(vPm10, sizeof(vPm10), "CAL");
    pmAccent = COL_CYAN;
  } else if (sys.hasSnapshot && s.sps30Ok) {
    snprintf(vPm25, sizeof(vPm25), "%.1f", s.correctedPm25);
    snprintf(vPm10, sizeof(vPm10), "%.1f", s.correctedPm10);
    pmAccent = getAqiColor(computeDisplayAqi(s.correctedPm25, s.correctedPm10));
    if (s.growthFactor > 1.01f) pmTag = "RH";
  }

  if (sys.sgp41Conditioning) {
    snprintf(vTvoc, sizeof(vTvoc), "COND");
    snprintf(vNox, sizeof(vNox), "COND");
    snprintf(vocUnit, sizeof(vocUnit), "10s warm-up");
    gasAccent = COL_CYAN;
  } else if (sys.hasSnapshot && s.sgp41Ok) {
    snprintf(vTvoc, sizeof(vTvoc), "%.0f", s.tvocUgM3);
    snprintf(vocUnit, sizeof(vocUnit), "Idx %ld ug/m3", static_cast<long>(s.vocIndex));
    snprintf(vNox, sizeof(vNox), "%ld", static_cast<long>(s.noxIndex));
    gasAccent = (s.vocIndex > 250 || s.noxIndex > 150) ? COL_UNHEALTHY : ((s.vocIndex > 150 || s.noxIndex > 50) ? COL_MOD : COL_GOOD);
  }

  if (sys.hasSnapshot && s.sht41Ok) {
    snprintf(vTemp, sizeof(vTemp), "%.1f", s.temperature);
    snprintf(vHum, sizeof(vHum), "%.1f", s.humidity);
    tempAccent = COL_BRAND;
    humAccent = s.highHumiditySwelling ? COL_MOD : COL_CYAN;
  }

  // Right 2x3 Metric Grid (x=140 / 229, y=34 / 94 / 154, w=83, h=54)
  drawModernTile(0, 140, 34,  83, 54, "PM2.5", vPm25, "ug/m3", pmAccent, pmTag, forceAll);
  drawModernTile(1, 229, 34,  83, 54, "PM10",  vPm10, "ug/m3", pmAccent, pmTag, forceAll);

  drawModernTile(2, 140, 94,  83, 54, "TVOC",  vTvoc, vocUnit, gasAccent, nullptr, forceAll);
  drawModernTile(3, 229, 94,  83, 54, "NOx",   vNox,  "/ 500 idx", gasAccent, nullptr, forceAll);

  drawModernTile(4, 140, 154, 83, 54, "TEMP",  vTemp, "deg C", tempAccent, nullptr, forceAll);
  drawModernTile(5, 229, 154, 83, 54, "HUMID", vHum,  "% RH",  humAccent, (sys.hasSnapshot && s.highHumiditySwelling) ? "HIGH" : nullptr, forceAll);

  drawBottomFooter(sys, forceAll);
}

// --- Boot Intro & Progress Updates ---
static void drawBootProgressBar(int pct) {
  int clamped = constrain(pct, 0, 100);
  int16_t bx = 46, by = 194, bw = 228, bh = 8;
  tft.fillRoundRect(bx, by, bw, bh, 4, COL_TRACK);
  tft.drawRoundRect(bx, by, bw, bh, 4, COL_BORDER);
  int16_t fillW = static_cast<int16_t>((bw - 2) * clamped / 100);
  if (fillW >= 4) {
    tft.fillRoundRect(bx + 1, by + 1, fillW, bh - 2, 3, COL_BRAND);
  }
}

static void displayInit() {
  pinMode(TFT_CS_PIN, OUTPUT);
  digitalWrite(TFT_CS_PIN, HIGH);

  pinMode(TFT_LED_PIN, OUTPUT);
  digitalWrite(TFT_LED_PIN, LOW);

  pinMode(TFT_RST_PIN, OUTPUT);
  digitalWrite(TFT_RST_PIN, HIGH);
  delay(10);
  digitalWrite(TFT_RST_PIN, LOW);
  delay(20);
  digitalWrite(TFT_RST_PIN, HIGH);
  delay(120);

  tftSpi.begin(TFT_SCK_PIN, -1, TFT_MOSI_PIN, TFT_CS_PIN);
  tft.begin(24000000);
  tftSpi.begin(TFT_SCK_PIN, -1, TFT_MOSI_PIN, TFT_CS_PIN);
  tft.setRotation(TFT_ROTATION);

  tft.fillScreen(COL_BG);

  const int16_t cx = 160, cy = 70;
  tft.drawCircle(cx, cy, 38, COL_BORDER);
  drawThickArc(cx, cy, 32, 4, -90, 270, COL_TRACK);

  tft.fillRoundRect(cx - 12, cy - 8, 24, 3, 1, COL_BRAND);
  tft.fillRoundRect(cx - 16, cy - 1, 32, 3, 1, COL_CYAN);
  tft.fillRoundRect(cx - 10, cy + 6, 20, 3, 1, COL_BRAND);

  tft.setFont(&FreeSansBold18pt7b);
  tft.setTextSize(1);
  int16_t x1 = 0, y1 = 0;
  uint16_t wTotal = 0, hTotal = 0;
  tft.getTextBounds("OxyNest.", 0, 0, &x1, &y1, &wTotal, &hTotal);
  int16_t startX = cx - x1 - static_cast<int16_t>(wTotal / 2);
  tft.setCursor(startX, 142);
  tft.setTextColor(COL_TEXT, COL_BG);
  tft.print("OxyNest");
  tft.setTextColor(COL_BRAND, COL_BG);
  tft.print(".");
  tft.setFont(nullptr);

  drawCenteredText("INTELLIGENT AIR PURIFICATION", 160, 158, nullptr, 1, COL_MUTED, COL_BG);
  drawBootProgressBar(0);

  fadeInBacklight();
  for (int deg = -90; deg <= 270; deg += 24) {
    drawThickArc(cx, cy, 32, 4, deg - 24, deg, (deg > 90) ? COL_CYAN : COL_BRAND);
    delay(10);
  }

  lastBootProgress = 0;
  displayInitialized = true;
  dashboardNeedsClear = true;
  cachedHeaderWifi = -1;
  cachedHeaderBle = -1;
  cachedHeaderSd = -1;
  cachedHeaderPower = -1;
  cachedHeaderMode[0] = '\0';
  heroArcCache.valid = false;
  heroStageCache.valid = false;
  heroLinesCache.valid = false;
  for (int i = 0; i < 6; i++) tileCache[i].shellDrawn = false;
  footerCache.valid = false;

  Serial.println("TFT Display initialized (OxyNest Zero-Lag Commercial 320x240 UI).");
}

static void displayShowBootStatus(const char* line1, const char* line2 = nullptr, int progressPct = -1) {
  if (!displayInitialized) return;

  if (progressPct >= 0) {
    int target = constrain(progressPct, 0, 100);
    if (target > lastBootProgress) {
      for (int p = lastBootProgress + 5; p < target; p += 5) {
        drawBootProgressBar(p);
        delay(10);
      }
    }
    drawBootProgressBar(target);
    lastBootProgress = target;
  }

  tft.fillRect(20, 174, 280, 14, COL_BG);
  if (line1 && line1[0] != '\0') {
    drawCenteredText(line1, 160, 180, nullptr, 1, COL_TEXT, COL_BG);
  }

  tft.fillRect(20, 208, 280, 14, COL_BG);
  if (line2 && line2[0] != '\0') {
    drawCenteredText(line2, 160, 214, nullptr, 1, COL_MUTED, COL_BG);
  }
}

static void displaySetNotice(const char* msg) {
  if (!msg) {
    lastStatusMsg[0] = '\0';
    return;
  }
  strncpy(lastStatusMsg, msg, sizeof(lastStatusMsg) - 1);
  lastStatusMsg[sizeof(lastStatusMsg) - 1] = '\0';
}

static void displayUpdate(const SensorSnapshot& s, const DisplaySystemState& sys) {
  renderDashboard(s, sys);
}
