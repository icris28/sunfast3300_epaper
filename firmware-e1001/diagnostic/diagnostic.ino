#include "driver.h"
#include "TFT_eSPI.h"

#ifndef EPAPER_ENABLE
#error "Select the E1001 display in driver.h and use Seeed_GFX."
#endif

EPaper epaper;

constexpr int PIN_RIGHT = 3;  // KEY0
constexpr int PIN_MIDDLE = 4; // KEY1
constexpr int PIN_LEFT = 5;   // KEY2
constexpr int BUTTONS[] = {PIN_LEFT, PIN_MIDDLE, PIN_RIGHT};
constexpr char const *NAMES[] = {"GAUCHE", "MILIEU", "DROITE"};
constexpr unsigned long DEBOUNCE_MS = 60;

bool stable[3] = {HIGH, HIGH, HIGH};
bool observed[3] = {HIGH, HIGH, HIGH};
unsigned long changedAt[3] = {0, 0, 0};
unsigned int pressCount[3] = {0, 0, 0};
int lastPressed = -1;

void drawScreen() {
  epaper.fillScreen(TFT_WHITE);
  epaper.fillRect(0, 0, 800, 80, TFT_BLACK);
  epaper.setTextColor(TFT_WHITE, TFT_BLACK);
  epaper.setTextSize(4);
  epaper.drawString("SUN FAST 3300", 24, 18);

  epaper.setTextColor(TFT_BLACK, TFT_WHITE);
  epaper.setTextSize(3);
  epaper.drawString("TEST E1001  800 x 480", 24, 105);
  epaper.drawLine(24, 160, 776, 160, TFT_BLACK);

  for (int i = 0; i < 3; ++i) {
    int x = 28 + i * 260;
    epaper.drawRect(x, 195, 228, 110, TFT_BLACK);
    epaper.drawString(NAMES[i], x + 12, 208);
    epaper.drawString(String(pressCount[i]), x + 12, 255);
  }

  epaper.setTextSize(2);
  epaper.drawString("Dernier bouton :", 28, 350);
  epaper.setTextSize(3);
  epaper.drawString(lastPressed < 0 ? "AUCUN" : NAMES[lastPressed], 28, 385);
  epaper.update();
}

void setup() {
  for (int i = 0; i < 3; ++i) {
    pinMode(BUTTONS[i], INPUT); // Seeed: active-low buttons
    stable[i] = observed[i] = digitalRead(BUTTONS[i]);
    changedAt[i] = millis();
  }
  epaper.begin();
  drawScreen();
}

void loop() {
  for (int i = 0; i < 3; ++i) {
    bool reading = digitalRead(BUTTONS[i]);
    if (reading != observed[i]) {
      observed[i] = reading;
      changedAt[i] = millis();
    }
    if (millis() - changedAt[i] >= DEBOUNCE_MS && reading != stable[i]) {
      stable[i] = reading;
      if (stable[i] == LOW) {
        ++pressCount[i];
        lastPressed = i;
        drawScreen();
      }
    }
  }
  delay(10);
}
