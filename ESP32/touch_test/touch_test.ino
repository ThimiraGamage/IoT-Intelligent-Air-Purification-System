// ============================================================================
// OxyNest 2.8" TFT Touch Diagnostic Utility (KMRTM28028-SPI / ILI9341 + HR2046)
// Uses the exact same HSPI pinout as ESP32/main_code/display_ui.h (no rewiring)
//
// Runs an electrical T_CS/T_OUT pull-up test + bit-banged HR2046 SPI probe
// BEFORE initializing ILI9341, then displays live IRQ, Z1, Z2, Z, RawX, RawY
// on both Serial Monitor (115200 baud) and the 2.8" TFT screen.
// Tip: Resistive touch panels respond best to a fingernail or stylus press.
// ============================================================================

#include <Arduino.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>

#define TFT_CS_PIN      33   // Display CS
#define TFT_DC_PIN      32   // Display D/C
#define TFT_RST_PIN     4    // Display RESET
#define TFT_MOSI_PIN    13   // Display SDI(MOSI) & Touch T_DIN
#define TFT_SCK_PIN     14   // Display SCK & Touch T_CLK
#define TFT_LED_PIN     27   // Backlight LED

#define TOUCH_CS_PIN    25   // Touch T_CS
#define TOUCH_MISO_PIN  26   // Touch T_OUT (keep Display SDO(MISO) unconnected)
#define TOUCH_IRQ_PIN   35   // Touch T_IRQ (optional input-only)

#define TFT_ROTATION    1    // Landscape 320x240

static SPIClass tftSpi(HSPI);
static Adafruit_ILI9341 tft(&tftSpi, TFT_DC_PIN, TFT_CS_PIN, TFT_RST_PIN);

static int preMisoCsHi = -1;
static int preMisoCsLo = -1;
static uint16_t preZ1 = 0;
static uint16_t preZ2 = 0;
static bool preProbeOk = false;

static unsigned long lastSerialMs = 0;
static unsigned long lastDrawMs = 0;
static int lastDrawnIrq = -1;
static uint16_t lastDrawnZ1 = 0xFFFF;
static uint16_t lastDrawnZ2 = 0xFFFF;
static uint16_t lastDrawnRx = 0xFFFF;
static uint16_t lastDrawnRy = 0xFFFF;
static bool lastDrawnTouched = false;
static bool warnedHwMismatch = false;

// Software SPI transfer (~100 kHz, SPI_MODE0) for pre-TFT electrical diagnosis
static uint8_t bitbangTransfer(uint8_t tx) {
  uint8_t rx = 0;
  for (int bit = 7; bit >= 0; bit--) {
    digitalWrite(TFT_MOSI_PIN, (tx >> bit) & 0x01);
    delayMicroseconds(5);
    digitalWrite(TFT_SCK_PIN, HIGH);
    delayMicroseconds(5);
    rx = static_cast<uint8_t>((rx << 1) | (digitalRead(TOUCH_MISO_PIN) & 0x01));
    digitalWrite(TFT_SCK_PIN, LOW);
  }
  return rx;
}

static uint16_t bitbangXptRead(uint8_t cmd) {
  bitbangTransfer(cmd);
  uint16_t hi = bitbangTransfer(0x00);
  uint16_t lo = bitbangTransfer(0x00);
  return static_cast<uint16_t>((((hi & 0x7F) << 8) | lo) >> 3);
}

static uint16_t xptRead(uint8_t cmd) {
  tftSpi.transfer(cmd);
  uint16_t hi = tftSpi.transfer(0x00);
  uint16_t lo = tftSpi.transfer(0x00);
  return static_cast<uint16_t>((((hi & 0x7F) << 8) | lo) >> 3);
}

static void drawCorners() {
  tft.drawCircle(16, 16, 8, ILI9341_CYAN);
  tft.setTextSize(1);
  tft.setTextColor(ILI9341_CYAN, ILI9341_BLACK);
  tft.setCursor(28, 13);
  tft.print("TL");

  tft.drawCircle(303, 16, 8, ILI9341_CYAN);
  tft.setCursor(278, 13);
  tft.print("TR");

  tft.drawCircle(16, 223, 8, ILI9341_CYAN);
  tft.setCursor(28, 220);
  tft.print("BL");

  tft.drawCircle(303, 223, 8, ILI9341_CYAN);
  tft.setCursor(278, 220);
  tft.print("BR");
}

static void drawPanel(int irq, uint16_t z1, uint16_t z2, int32_t z, uint16_t rx, uint16_t ry, bool touched) {
  tft.fillRect(28, 44, 264, 152, 0x10A2);
  tft.drawRect(28, 44, 264, 152, touched ? ILI9341_GREEN : ILI9341_DARKGREY);

  tft.setTextSize(2);
  tft.setTextColor(touched ? ILI9341_GREEN : ILI9341_YELLOW, 0x10A2);
  tft.setCursor(42, 52);
  tft.print(touched ? "STATUS: TOUCHED!" : "STATUS: IDLE    ");

  tft.setTextSize(2);
  tft.setTextColor(ILI9341_WHITE, 0x10A2);

  tft.setCursor(42, 78);
  tft.printf("IRQ:%d   Z:%ld", irq, static_cast<long>(z));

  tft.setCursor(42, 102);
  tft.printf("Z1:%-4u Z2:%-4u", z1, z2);

  tft.setCursor(42, 126);
  tft.printf("RawX: %u", rx);

  tft.setCursor(42, 150);
  tft.printf("RawY: %u", ry);

  tft.setTextSize(1);
  tft.setTextColor(preProbeOk ? ILI9341_CYAN : ILI9341_ORANGE, 0x10A2);
  tft.setCursor(42, 178);
  tft.printf("PreTFT CS:%d->%d Z1:%u Z2:%u", preMisoCsHi, preMisoCsLo, preZ1, preZ2);
}

void setup() {
  Serial.begin(115200);
  delay(400);
  Serial.println("\n=== OxyNest HR2046 / XPT2046 Touch Diagnostic ===");

  pinMode(TFT_LED_PIN, OUTPUT);
  digitalWrite(TFT_LED_PIN, HIGH);

  pinMode(TFT_CS_PIN, OUTPUT);
  digitalWrite(TFT_CS_PIN, HIGH);
  pinMode(TOUCH_CS_PIN, OUTPUT);
  digitalWrite(TOUCH_CS_PIN, HIGH);
  pinMode(TFT_SCK_PIN, OUTPUT);
  digitalWrite(TFT_SCK_PIN, LOW);
  pinMode(TFT_MOSI_PIN, OUTPUT);
  digitalWrite(TFT_MOSI_PIN, LOW);
  pinMode(TOUCH_IRQ_PIN, INPUT);

  // 1) Electrical T_CS / T_OUT pull-up test BEFORE starting HSPI or ILI9341
  pinMode(TOUCH_MISO_PIN, INPUT_PULLUP);
  digitalWrite(TOUCH_CS_PIN, HIGH);
  delayMicroseconds(50);
  preMisoCsHi = digitalRead(TOUCH_MISO_PIN);
  digitalWrite(TOUCH_CS_PIN, LOW);
  delayMicroseconds(50);
  preMisoCsLo = digitalRead(TOUCH_MISO_PIN);
  digitalWrite(TOUCH_CS_PIN, HIGH);
  pinMode(TOUCH_MISO_PIN, INPUT);

  // 2) Pure bit-banged HR2046 SPI probe BEFORE initializing ILI9341
  digitalWrite(TOUCH_CS_PIN, LOW);
  bitbangXptRead(0xB1);
  preZ1 = bitbangXptRead(0xB1);
  preZ2 = bitbangXptRead(0xC1);
  uint16_t preRx = bitbangXptRead(0xD1);
  uint16_t preRy = bitbangXptRead(0x90);
  digitalWrite(TOUCH_CS_PIN, HIGH);
  int preIrq = digitalRead(TOUCH_IRQ_PIN);

  preProbeOk = !((preZ1 == 0 && preZ2 == 0) || (preZ1 == 4095 && preZ2 == 4095));
  Serial.printf(
    "Pre-TFT bitbang probe: misoCsHi=%d misoCsLo=%d irq=%d z1=%u z2=%u rx=%u ry=%u\n",
    preMisoCsHi,
    preMisoCsLo,
    preIrq,
    preZ1,
    preZ2,
    preRx,
    preRy
  );

  // 3) Reset & initialize ILI9341 on HSPI
  pinMode(TFT_RST_PIN, OUTPUT);
  digitalWrite(TFT_RST_PIN, HIGH);
  delay(10);
  digitalWrite(TFT_RST_PIN, LOW);
  delay(20);
  digitalWrite(TFT_RST_PIN, HIGH);
  delay(120);

  tftSpi.begin(TFT_SCK_PIN, TOUCH_MISO_PIN, TFT_MOSI_PIN, TFT_CS_PIN);
  tft.begin(24000000);
  // Keep HSPI MISO pin (GPIO 26) intact after Adafruit_SPITFT::initSPI()
  tftSpi.begin(TFT_SCK_PIN, TOUCH_MISO_PIN, TFT_MOSI_PIN, TFT_CS_PIN);
  tft.setRotation(TFT_ROTATION);

  tft.fillScreen(ILI9341_BLACK);
  drawCorners();

  tft.setTextSize(1);
  tft.setTextColor(ILI9341_LIGHTGREY, ILI9341_BLACK);
  tft.setCursor(54, 12);
  tft.print("PRESS SCREEN WITH NAIL / STYLUS");
  tft.setCursor(44, 222);
  tft.print("Pins: CLK=14 CS=25 DIN=13 OUT=26 IRQ=35");

  drawPanel(preIrq, preZ1, preZ2, static_cast<int32_t>(preZ1) + 4095 - static_cast<int32_t>(preZ2), preRx, preRy, false);
  Serial.println("Ready. Press anywhere on screen (nail or stylus works best)...");
}

void loop() {
  digitalWrite(TFT_CS_PIN, HIGH);
  tftSpi.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  digitalWrite(TOUCH_CS_PIN, LOW);

  xptRead(0xB1); // Dummy conversion to settle multiplexer
  uint16_t z1 = xptRead(0xB1);
  uint16_t z2 = xptRead(0xC1);
  uint16_t rx = xptRead(0xD1);
  uint16_t ry = xptRead(0x90); // Final read uses PD=00 to power down ADC & re-enable IRQ

  digitalWrite(TOUCH_CS_PIN, HIGH);
  tftSpi.endTransaction();

  int irq = digitalRead(TOUCH_IRQ_PIN);
  int32_t z = static_cast<int32_t>(z1) + 4095 - static_cast<int32_t>(z2);
  bool busFloating = (z1 == 0 && z2 == 0) || (z1 == 4095 && z2 == 4095);
  bool touched = !busFloating && (irq == LOW || z > 150);

  if (preProbeOk && (z1 == 0 && z2 == 0) && !warnedHwMismatch) {
    warnedHwMismatch = true;
    Serial.println("WARNING: Pre-TFT bitbang succeeded, but HSPI returned 0/0 after TFT init!");
  }

  if (touched && rx > 20 && rx < 4075 && ry > 20 && ry < 4075) {
    int16_t px = static_cast<int16_t>(constrain(map(rx, 280, 3850, 0, 319), 0, 319));
    int16_t py = static_cast<int16_t>(constrain(map(ry, 240, 3850, 0, 239), 0, 239));
    tft.fillCircle(px, py, 3, ILI9341_MAGENTA);
  }

  unsigned long now = millis();
  bool changed = (irq != lastDrawnIrq) || (touched != lastDrawnTouched) ||
                 (abs(static_cast<int>(z1) - static_cast<int>(lastDrawnZ1)) > 20) ||
                 (abs(static_cast<int>(z2) - static_cast<int>(lastDrawnZ2)) > 20) ||
                 (abs(static_cast<int>(rx) - static_cast<int>(lastDrawnRx)) > 20) ||
                 (abs(static_cast<int>(ry) - static_cast<int>(lastDrawnRy)) > 20);

  if (changed || (now - lastDrawMs >= 500)) {
    lastDrawMs = now;
    lastDrawnIrq = irq;
    lastDrawnZ1 = z1;
    lastDrawnZ2 = z2;
    lastDrawnRx = rx;
    lastDrawnRy = ry;
    lastDrawnTouched = touched;
    drawPanel(irq, z1, z2, z, rx, ry, touched);
  }

  if (touched || (now - lastSerialMs >= 300)) {
    lastSerialMs = now;
    Serial.printf(
      "irq=%d  z1=%u  z2=%u  z=%ld  rawX=%u  rawY=%u  %s\n",
      irq,
      z1,
      z2,
      static_cast<long>(z),
      rx,
      ry,
      touched ? "[TOUCHED!]" : "[idle]"
    );
  }

  delay(touched ? 40 : 60);
}
