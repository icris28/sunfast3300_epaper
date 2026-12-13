#include "driver.h"
#include "terminus_font.h"
#include "TFT_eSPI.h"
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <math.h>
#include <string.h>
#include <time.h>

#if __has_include("wifi_config.h")
#include "wifi_config.h"
#else
#include "wifi_config.example.h"
#endif

#ifndef EPAPER_ENABLE
#error "Install Seeed_GFX and select BOARD_SCREEN_COMBO 520."
#endif

EPaper epaper;
Preferences preferences;
constexpr int BUTTONS[] = {5, 4, 3}; // left, middle, right; active low
constexpr unsigned long DEBOUNCE_MS = 60;
constexpr unsigned long FETCH_MS = 30000; // new AIS data every 30 s
constexpr int MAX_PARTIAL_UPDATES = 5; // next update is full after 5 partial updates
constexpr int MAX_BOATS = 12;
constexpr int MAX_POINTS = 24;
constexpr int MAX_SLOTS = 80;
constexpr int FRAME_STRIDE = 800 / 8;
constexpr int FRAME_BYTES = FRAME_STRIDE * 480;
static_assert(EPD_COLOR_DEPTH == 1, "Dirty regions require a 1-bit frame buffer");
const char *PAGES[] = {"LISTE", "GRAPHIQUE", "DETAIL"};

struct Boat {
  String name, mmsi;
  float distance = 0, bearing = 0, sog = 0, cog = 0;
  float lat = 0, lon = 0;
  float sog2 = 0, cog2 = 0, gain5 = 0, cpa = 0, tcpa = 0;
  float sog30 = 0, sog5 = 0, cog30 = 0, cog5 = 0, gain30 = 0, gain2 = 0;
  float sog30m = 0, cog30m = 0;
  float historyTime[MAX_POINTS], historyGap[MAX_POINTS];
  int historyCount = 0;
};
struct Weather {
  String name, cycle;
  time_t due = 0;
};
struct DirtyRect {
  int x, y, width, height;
};

Boat boats[MAX_BOATS];
Weather weather[3];
struct CrewMember { String name, status; };
CrewMember crew[5];
struct CrewSlot { int member, state; time_t start, end; };
CrewSlot slots[MAX_SLOTS];
int slotCount = 0;
bool crewDemo = false;
String iridiumTimes[4] = {"06:35", "18:35"};
int iridiumCount = 2;
bool firstRender = true;
int partialSinceFull = 0;
uint8_t *previousFrame = nullptr;
unsigned long pressedAt[3] = {0, 0, 0};
int boatCount = 0, page = 0, selected = 0;
float ownCog = 0, ownSog30m = 0, ownCog30m = 0;
bool stable[3] = {HIGH, HIGH, HIGH};
bool observed[3] = {HIGH, HIGH, HIGH};
unsigned long changedAt[3] = {0, 0, 0};
unsigned long lastFetch = 0, lastGood = 0, clockMillis = 0;
time_t clockUtc = 0;
time_t lastAcknowledgedDue = 0, displayedAlertDue = 0;
bool ackInitialized = false, preferencesReady = false;
String statusText = "CONFIGURATION WIFI";
bool haveData = false;
bool hasConfig = false;

time_t parseUtc(const char *value) {
  if (!value) return 0;
  int year, month, day, hour, minute, second;
  if (sscanf(value, "%d-%d-%dT%d:%d:%d",
             &year, &month, &day, &hour, &minute, &second) != 6) return 0;
  year -= month <= 2;
  int era = (year >= 0 ? year : year - 399) / 400;
  unsigned yoe = static_cast<unsigned>(year - era * 400);
  unsigned shiftedMonth = static_cast<unsigned>(month + (month > 2 ? -3 : 9));
  unsigned dayOfYear = (153 * shiftedMonth + 2) / 5 + day - 1;
  unsigned yearOfEra = yoe * 365 + yoe / 4 - yoe / 100 + dayOfYear;
  int days = era * 146097 + static_cast<int>(yearOfEra) - 719468;
  return static_cast<time_t>(days) * 86400 + hour * 3600 + minute * 60 + second;
}

time_t nowUtc() {
  return clockUtc ? clockUtc + (millis() - clockMillis) / 1000 : 0;
}

String clockText(bool localTime) {
  time_t now = nowUtc();
  if (!now) return "--:--";
  tm utc = *gmtime(&now);
  time_t localEpoch = now + LOCAL_UTC_OFFSET_HOURS * 3600;
  tm local = *gmtime(&localEpoch);
  char text[24];
  tm chosen = localTime ? local : utc;
  snprintf(text, sizeof(text), "%02d:%02d", chosen.tm_hour, chosen.tm_min);
  return String(text);
}

String weatherText(int i) {
  if (!weather[i].due || !nowUtc()) return "METEO EN ATTENTE";
  long minutes = (weather[i].due - nowUtc() + 59) / 60;
  if (minutes < 0) minutes = 0;
  char count[16];
  snprintf(count, sizeof(count), "%02ldh%02ld", minutes / 60, minutes % 60);
  return weather[i].name + " " + weather[i].cycle + " " + count;
}

time_t latestIridiumDue() {
  time_t now = nowUtc();
  if (!now || iridiumCount == 0) return 0;
  time_t local = now + LOCAL_UTC_OFFSET_HOURS * 3600;
  time_t dayStart = (local / 86400) * 86400;
  time_t latest = 0;
  for (int i = 0; i < iridiumCount; ++i) {
    int hour = iridiumTimes[i].substring(0, 2).toInt();
    int minute = iridiumTimes[i].substring(3, 5).toInt();
    time_t dueLocal = dayStart + hour * 3600 + minute * 60;
    if (dueLocal > local) dueLocal -= 86400;
    time_t dueUtc = dueLocal - LOCAL_UTC_OFFSET_HOURS * 3600;
    if (dueUtc > latest) latest = dueUtc;
  }
  return latest;
}

time_t pendingIridiumDue() {
  if (!ackInitialized) return 0;
  time_t due = latestIridiumDue();
  return due > lastAcknowledgedDue ? due : 0;
}

String iridiumTime(time_t dueUtc) {
  time_t local = dueUtc + LOCAL_UTC_OFFSET_HOURS * 3600;
  tm value = *gmtime(&local);
  char result[6];
  snprintf(result, sizeof(result), "%02d:%02d", value.tm_hour, value.tm_min);
  return String(result);
}

String iridiumText() {
  if (pendingIridiumDue()) return "IRIDIUM A ACQUITTER";
  time_t now = nowUtc();
  if (!now || iridiumCount == 0) return "";
  time_t local = now + LOCAL_UTC_OFFSET_HOURS * 3600;
  time_t dayStart = (local / 86400) * 86400;
  time_t next = 0;
  for (int i = 0; i < iridiumCount; ++i) {
    int hour = iridiumTimes[i].substring(0, 2).toInt();
    int minute = iridiumTimes[i].substring(3, 5).toInt();
    time_t dueLocal = dayStart + hour * 3600 + minute * 60;
    if (dueLocal <= local) dueLocal += 86400;
    time_t dueUtc = dueLocal - LOCAL_UTC_OFFSET_HOURS * 3600;
    if (!next || dueUtc < next) next = dueUtc;
  }
  long wait = (next - now + 59) / 60;
  char count[9];
  snprintf(count, sizeof(count), "%02ldH%02ld", wait / 60, wait % 60);
  return "IRIDIUM " + iridiumTime(next) + " DANS " + String(count);
}

bool configured() {
  return String(WIFI_SSID) != "A_REMPLIR" &&
         String(WIFI_PASSWORD) != "A_REMPLIR" &&
         String(FEED_TOKEN).length() >= 32;
}

bool fetchSnapshot() {
  if (WiFi.status() != WL_CONNECTED) {
    statusText = "WIFI DECONNECTE";
    return false;
  }
  WiFiClient client;
  HTTPClient http;
  http.useHTTP10(true);
  http.setTimeout(6000);
  if (!http.begin(client, FEED_URL)) {
    statusText = "ADRESSE PC INVALIDE";
    return false;
  }
  http.addHeader("Authorization", "Bearer " + String(FEED_TOKEN));
  int code = http.GET();
  if (code != 200) {
    statusText = code == 401 ? "JETON REFUSE" : "PC INJOIGNABLE";
    http.end();
    return false;
  }
  JsonDocument doc;
  DeserializationError error = deserializeJson(doc, http.getStream());
  http.end();
  if (error || doc["schema"].as<int>() != 1 || doc["targets"].isNull()) {
    statusText = "DONNEES AIS INVALIDES";
    return false;
  }

  clockUtc = parseUtc(doc["server_utc"].as<const char *>());
  clockMillis = millis();
  JsonObject own = doc["own"].as<JsonObject>();
  ownCog = own["cog"] | 0.0f;
  ownSog30m = own["sog_avg"]["1800"] | 0.0f;
  ownCog30m = own["cog_avg"]["1800"] | 0.0f;
  JsonArray targets = doc["targets"].as<JsonArray>();
  boatCount = min(static_cast<int>(targets.size()), MAX_BOATS);
  for (int i = 0; i < boatCount; ++i) {
    JsonObject row = targets[i];
    Boat &b = boats[i];
    b.name = row["name"].as<String>();
    char mmsi[10];
    snprintf(mmsi, sizeof(mmsi), "%09ld", row["mmsi"].as<long>());
    b.mmsi = mmsi;
    b.distance = row["distance_nm"] | 0.0f;
    b.bearing = row["bearing_deg"] | 0.0f;
    b.sog = row["sog"] | 0.0f;
    b.cog = row["cog"] | 0.0f;
    b.lat = row["lat"] | 0.0f;
    b.lon = row["lon"] | 0.0f;
    b.sog2 = row["sog_avg"]["120"] | 0.0f;
    b.sog30 = row["sog_avg"]["30"] | 0.0f;
    b.sog5 = row["sog_avg"]["300"] | 0.0f;
    b.cog2 = row["cog_avg"]["120"] | 0.0f;
    b.cog30 = row["cog_avg"]["30"] | 0.0f;
    b.cog5 = row["cog_avg"]["300"] | 0.0f;
    b.sog30m = row["sog_avg"]["1800"] | 0.0f;
    b.cog30m = row["cog_avg"]["1800"] | 0.0f;
    b.gain5 = row["gain_m"]["300"] | 0.0f;
    b.gain2 = row["gain_m"]["120"] | 0.0f;
    b.gain30 = row["gain_m"]["30"] | 0.0f;
    b.cpa = row["cpa_nm"] | 0.0f;
    b.tcpa = row["tcpa_min"] | 0.0f;
    JsonArray history = row["history"].as<JsonArray>();
    b.historyCount = min(static_cast<int>(history.size()), MAX_POINTS);
    int offset = static_cast<int>(history.size()) - b.historyCount;
    for (int j = 0; j < b.historyCount; ++j) {
      b.historyTime[j] = history[j + offset][0] | 0.0f;
      b.historyGap[j] = history[j + offset][1] | 0.0f;
    }
  }
  if (selected >= boatCount) selected = 0;
  JsonArray releases = doc["weather"].as<JsonArray>();
  for (int i = 0; i < 3; ++i) {
    JsonObject entry = releases[i];
    weather[i].name = i == 0 ? "ECMWF" : entry["model"].as<String>();
    weather[i].cycle = entry["cycle_utc"].as<String>();
    weather[i].due = parseUtc(entry["estimated_utc"].as<const char *>());
  }
  JsonObject crewConfig = doc["crew"].as<JsonObject>();
  JsonArray members = crewConfig["members"].as<JsonArray>();
  for (int i = 0; i < 5; ++i) {
    JsonObject member = members[i];
    crew[i].name = member["name"] | "";
    crew[i].status = member["status"] | "off";
  }
  crewDemo = crewConfig["demo"] | false;
  JsonArray slotRows = crewConfig["slots"].as<JsonArray>();
  slotCount = min(static_cast<int>(slotRows.size()), MAX_SLOTS);
  for (int i = 0; i < slotCount; ++i) {
    JsonObject row = slotRows[i];
    slots[i].member = row["member"] | 0;
    String state = row["status"] | "off";
    slots[i].state = state == "active" ? 2 : state == "standby" ? 1 : 0;
    slots[i].start = parseUtc(row["start"].as<const char *>());
    slots[i].end = parseUtc(row["end"].as<const char *>());
  }
  JsonArray calls = crewConfig["iridium_times"].as<JsonArray>();
  iridiumCount = min(static_cast<int>(calls.size()), 4);
  for (int i = 0; i < iridiumCount; ++i) iridiumTimes[i] = calls[i].as<String>();
  if (!ackInitialized && nowUtc()) {
    // On first installation, show only a due time from the last hour.
    lastAcknowledgedDue = nowUtc() - 3600;
    ackInitialized = true;
    if (preferencesReady) preferences.putLong64("ir_ack", lastAcknowledgedDue);
  }
  haveData = true;
  lastGood = millis();
  statusText = "DONNEES A JOUR";
  return true;
}

void label(int x, int y, const String &value, int size = 2) {
  epaper.setTextColor(TFT_BLACK, TFT_WHITE);
  epaper.setTextSize(size);
  epaper.drawString(value, x, y);
}

int termWidth(const String &value, int scale = 1, bool small = false) {
  int chars = 0;
  for (unsigned i = 0; i < value.length(); ++i) {
    uint8_t ch = static_cast<uint8_t>(value[i]);
    if (ch == 0xC2 && i + 1 < value.length() && static_cast<uint8_t>(value[i + 1]) == 0xB0) ++i;
    ++chars;
  }
  return chars * (small ? 8 : 10) * scale;
}

void terminus(int x, int y, const String &value, int scale = 1, bool small = false,
              uint16_t color = TFT_BLACK, bool crewFont = false) {
  const int w = crewFont ? 14 : small ? 8 : 10, h = crewFont ? 28 : small ? 16 : 20;
  for (unsigned i = 0; i < value.length(); ++i) {
    uint8_t ch = static_cast<uint8_t>(value[i]);
    if (ch == 0xC2 && i + 1 < value.length() && static_cast<uint8_t>(value[i + 1]) == 0xB0) {
      ch = 127; ++i;
    }
    int index = ch >= 32 && ch <= 126 ? ch - 32 : ch == 127 ? 95 : '?' - 32;
    const uint16_t *glyph = crewFont ? TERMINUS_CREW[index] : small ? TERMINUS_SMALL[index] : TERMINUS_LARGE[index];
    for (int row = 0; row < h; ++row) {
      uint16_t bits = glyph[row];
      for (int col = 0; col < w; ++col) {
        if (bits & (1 << (w - 1 - col)))
          epaper.fillRect(x + col * scale, y + row * scale, scale, scale, color);
      }
    }
    x += w * scale;
  }
}

String shortWait(long minutes) {
  if (minutes < 0) minutes = 0;
  if (minutes < 60) return String(minutes) + "'";
  char value[12];
  snprintf(value, sizeof(value), "%ldh%02ld", minutes / 60, minutes % 60);
  return String(value);
}

int timelineX(time_t localTime, time_t start) {
  return 100 + static_cast<int>((localTime - start) * 700.0f / 16200.0f);
}

void crewBand() {
  time_t now = nowUtc();
  time_t local = now + LOCAL_UTC_OFFSET_HOURS * 3600;
  time_t anchor = local ? local / 300 * 300 : 0;
  time_t start = anchor - 1800, end = anchor + 14400;
  int visibleSlots = 0;
  terminus(4, 305, "QUARTS");
  if (anchor) {
    for (time_t tick = (start / 1800 + 1) * 1800; tick <= end; tick += 1800) {
      int x = timelineX(tick, start);
      tm value = *gmtime(&tick);
      bool hour = value.tm_min == 0;
      epaper.drawLine(x, 328 - (hour ? 7 : 4), x, 328, TFT_BLACK);
      if (hour) { char hourText[5]; snprintf(hourText, sizeof(hourText), "%02dh", value.tm_hour);
        terminus(constrain(x - 15, 102, 768), 305, String(hourText)); }
    }
  }
  epaper.drawLine(0, 328, 799, 328, TFT_BLACK);
  for (int member = 0; member < 5; ++member) {
    int y = 330 + member * 30;
    String name = crew[member].name.substring(0, 3);
    if (crew[member].name.startsWith("Christ")) name = "Cri";
    terminus(4, y, name, 1, false, TFT_BLACK, true);
    time_t next = 0;
    for (int i = 0; i < slotCount; ++i) if (slots[i].member == member) {
      if (slots[i].start > now && (!next || slots[i].start < next)) next = slots[i].start;
      if (slots[i].end > now && (!next || slots[i].end < next)) next = slots[i].end;
      time_t a = slots[i].start + LOCAL_UTC_OFFSET_HOURS * 3600;
      time_t b = slots[i].end + LOCAL_UTC_OFFSET_HOURS * 3600;
      if (b <= start || a >= end) continue;
      int x0 = constrain(timelineX(a, start) + 2, 100, 800);
      int x1 = constrain(timelineX(b, start) - 2, 100, 800);
      int w = x1 - x0;
      if (w < 2) continue;
      ++visibleSlots;
      if (slots[i].state == 2) {
        epaper.fillRoundRect(x0, y + 2, w, 26, 5, TFT_BLACK);
        if (w > 120) {
          String label = iridiumTime(slots[i].start) + "-" + iridiumTime(slots[i].end);
          terminus(x0 + (w - termWidth(label)) / 2, y + 4, label, 1, false, TFT_WHITE);
        }
      } else {
        epaper.drawRoundRect(x0, y + 2, w, 26, 5, TFT_BLACK);
        if (slots[i].state == 1) {
          epaper.drawRoundRect(x0 + 1, y + 3, max(1, w - 2), 24, 4, TFT_BLACK);
          for (int hx = x0 - 26; hx < x1 + 26; hx += 6) {
            int xa = max(x0 + 2, hx), xb = min(x1 - 2, hx + 26);
            if (xa < xb) epaper.drawLine(xa, y + 27 - (xa - hx), xb, y + 27 - (xb - hx), TFT_BLACK);
          }
        }
      }
    }
    if (next) {
      String wait = shortWait((next - now + 59) / 60);
      terminus(98 - termWidth(wait), y + 4, wait);
    }
    if (member < 4) epaper.drawLine(0, y + 29, 799, y + 29, TFT_BLACK);
  }
  if (anchor) {
    time_t dayStart = anchor / 86400 * 86400;
    for (int i = 0; i < iridiumCount; ++i) {
      int hour = iridiumTimes[i].substring(0, 2).toInt();
      int minute = iridiumTimes[i].substring(3, 5).toInt();
      for (int day = -1; day <= 1; ++day) {
        time_t due = dayStart + day * 86400 + hour * 3600 + minute * 60;
        if (due < start || due > end) continue;
        int x = timelineX(due, start);
        for (int y = 330; y < 480; y += 6) epaper.drawLine(x, y, x, min(y + 2, 479), TFT_BLACK);
        String label = due > anchor ? "IR " + shortWait((due - anchor + 59) / 60) : "IR";
        int w = termWidth(label, 1, true) + 8;
        int bx = constrain(x - w / 2, 100, 800 - w);
        epaper.fillRoundRect(bx, 305, w, 18, 3, TFT_BLACK);
        terminus(bx + 4, 306, label, 1, true, TFT_WHITE);
      }
    }
    if (crewDemo && visibleSlots) {
      int x = timelineX(anchor + 1500, start);
      for (int y = 330; y < 480; y += 6) epaper.drawLine(x, y, x, min(y + 2, 479), TFT_BLACK);
      epaper.fillRoundRect(x - 23, 305, 46, 18, 3, TFT_BLACK);
      terminus(x - 20, 306, "IR EX", 1, true, TFT_WHITE);
    }
    int x = timelineX(anchor, start);
    for (int offset : {-4, 4}) for (int d = -1; d <= 1; ++d)
      epaper.drawLine(x + offset + d, 323, x + offset + d, 479, TFT_WHITE);
    for (int d = -1; d <= 1; ++d) epaper.drawLine(x + d, 323, x + d, 479, TFT_BLACK);
    epaper.fillTriangle(x - 6, 316, x + 6, 316, x, 324, TFT_BLACK);
  }
  if (!visibleSlots) {
    String message = slotCount ? "AUCUN QUART SUR CETTE PERIODE" : "PLANNING A SAISIR";
    epaper.fillRect(196, 388, 598, 40, TFT_WHITE);
    terminus(496 - termWidth(message, 2, true) / 2, 392, message, 2, true);
  }
}

void frame() {
  epaper.fillScreen(TFT_WHITE);
  epaper.fillRect(0, 0, 800, 64, TFT_BLACK);
  terminus(8, 0, "LOC " + clockText(true), 2, false, TFT_WHITE);
  terminus(8, 34, "UTC " + clockText(false), 2, true, TFT_WHITE);
  epaper.drawLine(242, 5, 242, 58, TFT_WHITE);
  epaper.drawLine(580, 5, 580, 58, TFT_WHITE);
  terminus(260, 0, "NOUS  SOG / COG 30'", 1, false, TFT_WHITE);
  terminus(264, 22, haveData ? String(ownSog30m, 1) : "--.-", 2, false, TFT_WHITE);
  terminus(350, 39, "kn", 1, false, TFT_WHITE);
  terminus(408, 22, haveData ? String(static_cast<int>(roundf(ownCog30m)) % 360) + "°" : "---°", 2, false, TFT_WHITE);
  String call = iridiumText(), irTop = "IR --:--", irBottom = "";
  if (pendingIridiumDue()) {
    irTop = "IRIDIUM"; irBottom = "A ACQUITTER";
  } else if (call.length()) {
    irTop = "IR " + call.substring(8, 13);
    irBottom = call.substring(14); irBottom.replace("H", "h");
  }
  terminus(792 - termWidth(irTop, 2), 0, irTop, 2, false, TFT_WHITE);
  terminus(792 - termWidth(irBottom, 2, true), 34, irBottom, 2, true, TFT_WHITE);
  for (int i = 0; i < 3; ++i) {
    String count = "--h--";
    if (weather[i].due && nowUtc()) {
      String weatherLine = weatherText(i);
      count = weatherLine.substring(weatherLine.lastIndexOf(' ') + 1);
    }
    String model = i == 0 ? "ECMWF" : i == 1 ? "GFS" : "AIFS";
    terminus(8 + i * 172, 65, model + " +" + count);
  }
  String note = !haveData ? "ATTENTE" : statusText != "DONNEES A JOUR" ? "HORS LIGNE" : crewDemo ? "DEMO AIS" : "AIS";
  terminus(792 - termWidth(note), 65, note);
  epaper.drawLine(0, 87, 799, 87, TFT_BLACK);
  crewBand();
}

void relativeArrow(int x, int y, float bearing) {
  float angle = (bearing - ownCog) * PI / 180.0f;
  float dx = sinf(angle), dy = -cosf(angle);
  for (int offset = -2; offset <= 2; ++offset)
    epaper.drawLine(x - dx * 12 - dy * offset, y - dy * 12 + dx * offset,
                    x + dx * 9 - dy * offset, y + dy * 9 + dx * offset, TFT_BLACK);
  epaper.fillTriangle(x + dx * 19, y + dy * 19,
                      x + dx * 5 - dy * 8, y + dy * 5 + dx * 8,
                      x + dx * 5 + dy * 8, y + dy * 5 - dx * 8, TFT_BLACK);
}

void boatName(const String &value, int y) {
  String name = value; name.toUpperCase();
  if (name.length() <= 11) {
    terminus(38, y + 18, name, 2, true);
    return;
  }
  int cut = name.lastIndexOf(' ', 11);
  if (cut < 1) cut = 11;
  String second = name.substring(cut); second.trim();
  if (second.length() > 11) second = second.substring(0, 10) + ".";
  terminus(38, y + 1, name.substring(0, cut), 2, true);
  terminus(38, y + 33, second, 2, true);
}

void tablePage() {
  int start = selected / 3 * 3;
  for (int row = 0; row < 3 && start + row < boatCount; ++row) {
    const Boat &b = boats[start + row];
    int y = 88 + row * 72;
    relativeArrow(18, y + 35, b.bearing);
    boatName(b.name, y);
    String distance = String(b.distance, b.distance < 100 ? 2 : 1);
    terminus(222, y, distance, termWidth(distance, 3) <= 132 ? 3 : 2);
    terminus(314, y + 49, "NM");
    String speed = String(b.sog30m, 1);
    terminus(362, y, speed, termWidth(speed, 3) <= 90 ? 3 : 2);
    int sogTenths = static_cast<int>(roundf((b.sog30m - ownSog30m) * 10));
    String sogGap = (sogTenths >= 0 ? "+" : "") + String(sogTenths / 10.0f, 1);
    terminus(460, y + 15, sogGap, 2);
    terminus(362, y + 49, "SOG");
    terminus(572, y, String(static_cast<int>(roundf(b.cog30m)) % 360) + "°", 3);
    int cogDelta = static_cast<int>(roundf(fmodf(b.cog30m - ownCog30m + 540.0f, 360.0f) - 180.0f));
    String cogGap = (cogDelta >= 0 ? "+" : "") + String(cogDelta);
    terminus(792 - termWidth(cogGap, 2), y + 15, cogGap, 2);
    terminus(572, y + 49, "COG");
    for (int boundary : {218, 354, 564})
      epaper.drawLine(boundary, y + 4, boundary, y + 67, TFT_BLACK);
    epaper.drawLine(0, y + 71, 799, y + 71, TFT_BLACK);
  }
}

void graphPage() {
  const Boat &b = boats[selected];
  terminus(25, 91, b.name.substring(0, 15), 2, true);
  String gap = "ECART " + String(b.distance, 2) + " NM";
  terminus(780 - termWidth(gap, 1, true), 96, gap, 1, true);
  epaper.drawLine(80, 119, 80, 245, TFT_BLACK);
  epaper.drawLine(80, 245, 746, 245, TFT_BLACK);
  if (b.historyCount > 1) {
    float low = b.historyGap[0], high = low;
    for (int i = 1; i < b.historyCount; ++i) {
      low = min(low, b.historyGap[i]); high = max(high, b.historyGap[i]);
    }
    float pad = max(0.05f, (high - low) * 0.15f);
    low -= pad; high += pad;
    float first = b.historyTime[0], last = b.historyTime[b.historyCount - 1];
    for (int i = 1; i < b.historyCount; ++i) {
      int x0 = 90 + static_cast<int>(640 * (b.historyTime[i - 1] - first) / max(1.0f, last - first));
      int x1 = 90 + static_cast<int>(640 * (b.historyTime[i] - first) / max(1.0f, last - first));
      int y0 = 238 - static_cast<int>(110 * (b.historyGap[i - 1] - low) / (high - low));
      int y1 = 238 - static_cast<int>(110 * (b.historyGap[i] - low) / (high - low));
      epaper.drawLine(x0, y0, x1, y1, TFT_BLACK);
      epaper.drawLine(x0, y0 + 1, x1, y1 + 1, TFT_BLACK);
    }
    terminus(10, 125, String(high, 2), 1, true);
    terminus(10, 225, String(low, 2), 1, true);
  } else terminus(220, 175, "HISTORIQUE EN ATTENTE", 1, true);
  terminus(80, 252, "-5 MIN", 1, true);
  terminus(620, 252, "MAINTENANT", 1, true);
  terminus(80, 279, "DISTANCE NM / HAUSSE = ECART AUGMENTE", 1, true);
}

void detailPage() {
  const Boat &b = boats[selected];
  terminus(25, 90, b.name.substring(0, 16), 2, true);
  terminus(620, 96, "MMSI " + b.mmsi, 1, true);
  epaper.drawLine(390, 128, 390, 301, TFT_BLACK);
  String leftLabels[] = {"DISTANCE", "RELEVEMENT", "CPA / TCPA", "GAIN 5 MIN"};
  String leftValues[] = {String(b.distance, 2) + " NM", String(b.bearing, 0) + "°",
                         String(b.cpa, 2) + " NM / " + String(b.tcpa, 0) + " min",
                         (b.gain5 >= 0 ? "+" : "") + String(b.gain5, 0) + " m"};
  String rightLabels[] = {"SOG / COG ACTUELS", "SOG MOY 30 MIN", "COG MOY 30 MIN", "SOG 30S / 2M / 5M"};
  String rightValues[] = {String(b.sog, 1) + " kn / " + String(b.cog, 0) + "°",
                          String(b.sog30m, 1) + " kn", String(b.cog30m, 0) + "°",
                          String(b.sog30, 1) + " / " + String(b.sog2, 1) + " / " + String(b.sog5, 1)};
  for (int i = 0; i < 4; ++i) {
    int y = 129 + i * 43;
    terminus(28, y, leftLabels[i], 1, true);
    terminus(28, y + 17, leftValues[i], 1, false);
    terminus(414, y, rightLabels[i], 1, true);
    terminus(414, y + 17, rightValues[i], 1, false);
  }
}

// Compare 1-bit frame-buffer bytes; x is aligned to the controller's 8-pixel window.
bool dirtyRect(const uint8_t *current, int firstRow, int lastRow, int &x, int &y, int &width, int &height) {
  int left = FRAME_STRIDE, right = -1, top = lastRow, bottom = -1;
  for (int y = firstRow; y < lastRow; ++y) {
    int offset = y * FRAME_STRIDE;
    for (int bx = 0; bx < FRAME_STRIDE; ++bx) {
      if (current[offset + bx] == previousFrame[offset + bx]) continue;
      left = min(left, bx);
      right = max(right, bx);
      top = min(top, y);
      bottom = max(bottom, y);
    }
  }
  if (right < 0) return false;
  x = left * 8; y = top; width = (right - left + 1) * 8; height = bottom - top + 1;
  return true;
}

void refreshDisplay() {
  const uint8_t *current = static_cast<const uint8_t *>(epaper.getPointer());
  if (!current) return;
  if (firstRender || !previousFrame) {
    epaper.update();
    firstRender = false;
    partialSinceFull = 0;
    if (previousFrame) memcpy(previousFrame, current, FRAME_BYTES);
    return;
  }
  DirtyRect regions[3];
  int count = 0;
  if (dirtyRect(current, 0, 88, regions[count].x, regions[count].y, regions[count].width, regions[count].height)) ++count;
  if (dirtyRect(current, 88, 304, regions[count].x, regions[count].y, regions[count].width, regions[count].height)) ++count;
  if (dirtyRect(current, 304, 480, regions[count].x, regions[count].y, regions[count].width, regions[count].height)) ++count;
  if (!count) return;
  if (partialSinceFull >= MAX_PARTIAL_UPDATES) {
    epaper.update();
    partialSinceFull = 0;
  } else {
    for (int i = 0; i < count; ++i) {
      const DirtyRect &r = regions[i];
      epaper.updataPartial(r.x, r.y, r.width, r.height);
    }
    ++partialSinceFull;
  }
  memcpy(previousFrame, current, FRAME_BYTES);
}

void iridiumAlertPage(time_t due) {
  epaper.drawRect(76, 93, 648, 201, TFT_BLACK);
  terminus(175, 102, "IRIDIUM", 4, false);
  terminus(225, 191, "VACATION " + iridiumTime(due), 2, true);
  terminus(204, 263, "BOUTON CENTRAL : ACQUITTER", 1, true);
}

void render() {
  frame();
  time_t alert = pendingIridiumDue();
  displayedAlertDue = alert;
  if (alert) {
    iridiumAlertPage(alert);
  } else if (!haveData || boatCount == 0) {
    label(130, 239, !haveData ? statusText : "AUCUNE CIBLE SURVEILLEE", 3);
  } else {
    switch (page) {
      case 0: tablePage(); break;
      case 1: graphPage(); break;
      default: detailPage(); break;
    }
  }
  refreshDisplay();
}

void setup() {
  for (int i = 0; i < 3; ++i) {
    pinMode(BUTTONS[i], INPUT);
    stable[i] = observed[i] = digitalRead(BUTTONS[i]);
    changedAt[i] = millis();
  }
  preferencesReady = preferences.begin("ais-race", false);
  if (preferencesReady && preferences.isKey("ir_ack")) {
    lastAcknowledgedDue = static_cast<time_t>(preferences.getLong64("ir_ack", 0));
    ackInitialized = true;
  }
  epaper.begin();
  previousFrame = static_cast<uint8_t *>(ps_malloc(FRAME_BYTES));
  if (!previousFrame) previousFrame = static_cast<uint8_t *>(malloc(FRAME_BYTES));
  hasConfig = configured();
  if (!hasConfig) {
    statusText = "CONFIGURER wifi_config.h";
    render();
    return;
  }
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  statusText = "CONNEXION WIFI";
  render();
  lastFetch = millis() - FETCH_MS;
}

void loop() {
  if (hasConfig && millis() - lastFetch >= FETCH_MS) {
    lastFetch = millis();
    if (WiFi.status() != WL_CONNECTED) {
      WiFi.reconnect();
      statusText = "WIFI DECONNECTE";
      render();
    } else {
      fetchSnapshot();
      render();
    }
  }
  if (ackInitialized && pendingIridiumDue() != displayedAlertDue) render();
  for (int i = 0; i < 3; ++i) {
    bool reading = digitalRead(BUTTONS[i]);
    if (reading != observed[i]) {
      observed[i] = reading;
      changedAt[i] = millis();
    }
    if (millis() - changedAt[i] >= DEBOUNCE_MS && reading != stable[i]) {
      stable[i] = reading;
      if (stable[i] == LOW) {
        pressedAt[i] = millis();
      } else {
        if (i == 1 && millis() - pressedAt[i] >= 2000) {
          // Manual deep refresh for accumulated ghosting.
          epaper.update();
          partialSinceFull = 0;
          if (previousFrame) {
            const void *current = epaper.getPointer();
            if (current) memcpy(previousFrame, current, FRAME_BYTES);
          }
        } else {
          if (i == 1 && pendingIridiumDue()) {
            lastAcknowledgedDue = pendingIridiumDue();
            if (preferencesReady) preferences.putLong64("ir_ack", lastAcknowledgedDue);
          } else {
            if (i == 0) page = (page + 2) % 3;
            if (i == 1 && boatCount) selected = (selected + 1) % boatCount;
            if (i == 2) page = (page + 1) % 3;
          }
          render();
        }
      }
    }
  }
  delay(10);
}
