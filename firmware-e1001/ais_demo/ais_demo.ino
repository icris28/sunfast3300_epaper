#include "driver.h"
#include "TFT_eSPI.h"

#ifndef EPAPER_ENABLE
#error "Install Seeed_GFX and select BOARD_SCREEN_COMBO 520."
#endif

EPaper epaper;

struct Boat {
  const char *name;
  const char *mmsi;
  float distance;
  int bearing;
  float sog;
  int cog;
  int gain5;
  float cpa;
  int tcpa;
  int mapX;
  int mapY;
};

// Fixed data for checking the layout on the real panel.
const Boat boats[] = {
  {"RAGING BEE", "227000101", 0.42f, 32, 8.5f, 217, 126, 0.31f, 18, 374, 220},
  {"JPK 1030", "227000102", 0.81f, 98, 8.3f, 219, 42, 0.62f, 29, 478, 269},
  {"BLUE WAVE", "227000103", 1.12f, 305, 7.9f, 210, -75, 0.87f, 42, 194, 200},
  {"FAST LANE", "227000104", 0.64f, 183, 8.1f, 205, 31, 0.55f, 24, 306, 328},
  {"SIRENE", "227000105", 1.37f, 260, 7.6f, 224, -18, 1.01f, 55, 172, 284},
  {"ALIZE", "227000106", 1.56f, 47, 8.0f, 214, 61, 1.22f, 62, 465, 160},
};
constexpr int BOAT_COUNT = sizeof(boats) / sizeof(boats[0]);

constexpr int BUTTONS[] = {5, 4, 3}; // left, middle, right; active low
constexpr unsigned long DEBOUNCE_MS = 60;
bool stable[3] = {HIGH, HIGH, HIGH};
bool observed[3] = {HIGH, HIGH, HIGH};
unsigned long changedAt[3] = {0, 0, 0};
int page = 0;
int selected = 0;
const char *PAGES[] = {"CARTE", "TABLEAU", "GRAPHIQUE", "DETAIL"};

void label(int x, int y, const String &value, int size = 2) {
  epaper.setTextColor(TFT_BLACK, TFT_WHITE);
  epaper.setTextSize(size);
  epaper.drawString(value, x, y);
}

void bar() {
  epaper.fillScreen(TFT_WHITE);
  epaper.fillRect(0, 0, 800, 48, TFT_BLACK);
  epaper.setTextColor(TFT_WHITE, TFT_BLACK);
  epaper.setTextSize(3);
  epaper.drawString("AIS RACE / SF3300", 18, 9);
  epaper.setTextSize(2);
  epaper.drawString(PAGES[page], 630, 14);
  label(18, 57, "DEMONSTRATION SUR E1001", 2);
  label(18, 80, "HEURE / METEO : EN ATTENTE DU WIFI", 2);
  epaper.drawLine(18, 106, 782, 106, TFT_BLACK);
  epaper.drawLine(18, 430, 782, 430, TFT_BLACK);
  label(34, 447, "< PAGE", 2);
  label(334, 447, "O CIBLE", 2);
  label(657, 447, "PAGE >", 2);
  epaper.drawLine(264, 438, 264, 472, TFT_BLACK);
  epaper.drawLine(536, 438, 536, 472, TFT_BLACK);
}

void mapPage() {
  constexpr int cx = 310, cy = 265;
  epaper.drawCircle(cx, cy, 58, TFT_BLACK);
  epaper.drawCircle(cx, cy, 116, TFT_BLACK);
  epaper.drawCircle(cx, cy, 174, TFT_BLACK);
  label(28, 114, "CERCLES 0.5 / 1 / 1.5 NM", 2);
  epaper.fillTriangle(cx, cy - 13, cx - 12, cy + 12, cx + 12, cy + 12, TFT_BLACK);
  label(cx + 15, cy + 12, "NOUS", 2);
  for (int i = 0; i < BOAT_COUNT; ++i) {
    const Boat &b = boats[i];
    if (i == selected) epaper.fillCircle(b.mapX, b.mapY, 9, TFT_BLACK);
    else epaper.drawCircle(b.mapX, b.mapY, 8, TFT_BLACK);
    label(b.mapX + 11, b.mapY - 13, String(i + 1), 2);
  }
  epaper.drawLine(592, 113, 592, 420, TFT_BLACK);
  const Boat &b = boats[selected];
  label(607, 120, String(selected + 1) + " / " + b.name, 2);
  label(607, 166, String(b.distance, 2) + " NM", 4);
  label(607, 216, String(b.bearing) + " deg REL", 2);
  label(607, 262, String(b.sog, 1) + " kn", 3);
  label(607, 294, "SOG MOY 2 MIN", 2);
  label(607, 337, String(b.cog) + " deg", 3);
  label(607, 372, "COG MOY 2 MIN", 2);
  label(607, 402, "CPA " + String(b.cpa, 2) + " NM", 2);
}

void tablePage() {
  label(24, 116, "CIBLE", 2);
  label(268, 116, "DIST", 2);
  label(370, 116, "SOG", 2);
  label(475, 116, "COG", 2);
  label(580, 116, "GAIN 5M", 2);
  epaper.drawLine(20, 144, 780, 144, TFT_BLACK);
  for (int i = 0; i < BOAT_COUNT; ++i) {
    int y = 153 + i * 44;
    const Boat &b = boats[i];
    if (i == selected) epaper.drawRect(20, y - 5, 760, 40, TFT_BLACK);
    label(29, y, b.name, 2);
    label(268, y, String(b.distance, 2), 2);
    label(370, y, String(b.sog, 1), 2);
    label(475, y, String(b.cog), 2);
    label(580, y, (b.gain5 >= 0 ? "+" : "") + String(b.gain5) + " m", 2);
  }
}

void graphPage() {
  const Boat &b = boats[selected];
  label(26, 116, b.name, 3);
  label(490, 120, "ECART " + String(b.distance, 2) + " NM", 2);
  epaper.drawLine(80, 175, 80, 356, TFT_BLACK);
  epaper.drawLine(80, 356, 746, 356, TFT_BLACK);
  const int offsets[] = {31, 28, 25, 22, 24, 16, 11, 8, 7, 0};
  int previousX = 0, previousY = 0;
  for (int i = 0; i < 10; ++i) {
    int x = 90 + i * 70;
    int y = 220 + offsets[i] * 3;
    if (i) {
      epaper.drawLine(previousX, previousY, x, y, TFT_BLACK);
      epaper.drawLine(previousX, previousY + 1, x, y + 1, TFT_BLACK);
    }
    previousX = x;
    previousY = y;
  }
  label(80, 373, "-5 MIN", 2);
  label(590, 373, "MAINTENANT", 2);
  label(80, 405, "COURBE FICTIVE POUR TEST DE LECTURE", 2);
}

void detailPage() {
  const Boat &b = boats[selected];
  label(25, 115, b.name, 4);
  label(28, 158, "MMSI " + String(b.mmsi), 2);
  epaper.drawLine(390, 156, 390, 420, TFT_BLACK);
  label(28, 196, "DISTANCE", 2);
  label(28, 222, String(b.distance, 2) + " NM", 3);
  label(28, 276, "RELEVEMENT", 2);
  label(28, 302, String(b.bearing) + " deg", 3);
  label(28, 359, "CPA / TCPA", 2);
  label(28, 385, String(b.cpa, 2) + " NM / " + String(b.tcpa) + " min", 2);
  label(414, 190, "SOG MOY 2 MIN", 2);
  label(414, 217, String(b.sog, 1) + " kn", 3);
  label(414, 276, "COG MOY 2 MIN", 2);
  label(414, 303, String(b.cog) + " deg", 3);
  label(414, 360, "GAIN 5 MIN", 2);
  label(414, 387, (b.gain5 >= 0 ? "+" : "") + String(b.gain5) + " m", 3);
}

void render() {
  bar();
  switch (page) {
    case 0: mapPage(); break;
    case 1: tablePage(); break;
    case 2: graphPage(); break;
    default: detailPage(); break;
  }
  epaper.update(); // One full refresh only after a button press.
}

void setup() {
  for (int i = 0; i < 3; ++i) {
    pinMode(BUTTONS[i], INPUT);
    stable[i] = observed[i] = digitalRead(BUTTONS[i]);
    changedAt[i] = millis();
  }
  epaper.begin();
  render();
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
        if (i == 0) page = (page + 3) % 4;
        if (i == 1) selected = (selected + 1) % BOAT_COUNT;
        if (i == 2) page = (page + 1) % 4;
        render();
      }
    }
  }
  delay(10);
}
