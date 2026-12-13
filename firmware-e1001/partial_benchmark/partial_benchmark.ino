#include "driver.h"
#include "TFT_eSPI.h"
#include <limits.h>

#ifndef EPAPER_ENABLE
#error "Install Seeed_GFX and select BOARD_SCREEN_COMBO 520."
#endif
#ifndef USE_PARTIAL_EPAPER
#error "The selected Seeed_GFX setup does not support partial updates."
#endif

EPaper epaper;
constexpr int BOX_X = 224, BOX_Y = 185, BOX_W = 352, BOX_H = 110;
const char *VALUES[] = {"000.00", "888.88", "123.45", "678.90", "101.01"};
constexpr int FULL_COUNT = 5, PARTIAL_COUNT = 20;
unsigned long fullTotal = 0, partialTotal = 0;
unsigned long fullMin = ULONG_MAX, fullMax = 0;
unsigned long partialMin = ULONG_MAX, partialMax = 0;

void drawText(int x, int y, const String &value, int size) {
  epaper.setTextColor(TFT_BLACK, TFT_WHITE);
  epaper.setTextSize(size);
  epaper.drawString(value, x, y);
}

void drawFrame(const char *phase) {
  epaper.fillScreen(TFT_WHITE);
  epaper.fillRect(0, 0, 800, 65, TFT_BLACK);
  epaper.setTextColor(TFT_WHITE, TFT_BLACK);
  epaper.setTextSize(3);
  epaper.drawString("E1001 / TEST RAFRAICHISSEMENT", 18, 15);
  drawText(30, 92, phase, 3);
  drawText(30, 137, "Meme zone de chiffres pour les deux modes", 2);
  drawText(30, 328, "Observe: duree, clignotement, traces / fantomes", 2);
  drawText(30, 393, "Mesures affichees en fin d'essai", 2);
  epaper.drawLine(20, 427, 780, 427, TFT_BLACK);
  drawText(150, 447, "5 COMPLETS + 20 PARTIELS / ATTENDRE", 2);
}

void drawValue(const char *value) {
  epaper.fillRect(BOX_X, BOX_Y, BOX_W, BOX_H, TFT_WHITE);
  epaper.drawRect(BOX_X, BOX_Y, BOX_W, BOX_H, TFT_BLACK);
  drawText(BOX_X + 30, BOX_Y + 30, value, 5);
}

void logMeasure(bool partial, int index, unsigned long elapsed) {
  unsigned long &total = partial ? partialTotal : fullTotal;
  unsigned long &minimum = partial ? partialMin : fullMin;
  unsigned long &maximum = partial ? partialMax : fullMax;
  total += elapsed;
  minimum = min(minimum, elapsed);
  maximum = max(maximum, elapsed);
  Serial1.printf("%s %02d: %lu ms\r\n",
                 partial ? "PARTIEL" : "COMPLET", index + 1, elapsed);
}

void setup() {
  Serial1.begin(115200, SERIAL_8N1, 44, 43);
  epaper.begin();
  drawFrame("DEPART DANS 3 SECONDES");
  drawValue("-----");
  epaper.update();
  Serial1.println("Test E1001: 5 complets puis 20 partiels.");
  delay(3000);

  drawFrame("PHASE 1 : rafraichissement complet");
  for (int i = 0; i < FULL_COUNT; ++i) {
    drawValue(VALUES[i % 5]);
    unsigned long start = millis();
    epaper.update();
    logMeasure(false, i, millis() - start);
    delay(1500);
  }

  drawFrame("PHASE 2 : rafraichissement partiel");
  epaper.update(); // Seed a clean full image before the partial series.
  for (int i = 0; i < PARTIAL_COUNT; ++i) {
    drawValue(VALUES[(i + 1) % 5]);
    unsigned long start = millis();
    epaper.updataPartial(BOX_X, BOX_Y, BOX_W, BOX_H);
    logMeasure(true, i, millis() - start);
    delay(1500);
  }
  Serial1.printf("MOYENNE COMPLET: %lu ms (%lu-%lu)\r\n",
                 fullTotal / FULL_COUNT, fullMin, fullMax);
  Serial1.printf("MOYENNE PARTIEL: %lu ms (%lu-%lu)\r\n",
                 partialTotal / PARTIAL_COUNT, partialMin, partialMax);
  Serial1.println("Inspecter les traces residuelles sur les chiffres.");
  epaper.fillRect(24, 382, 752, 43, TFT_WHITE);
  drawText(30, 393, "COMPLET " + String(fullTotal / FULL_COUNT) +
           " ms  /  PARTIEL " + String(partialTotal / PARTIAL_COUNT) + " ms", 2);
  epaper.updataPartial(24, 382, 752, 43);
}

void loop() {
  delay(100);
}
