// HoloCube display engine (STM32 side of the Arduino UNO Q)
//
// Upload this once. It never needs changing for new content: Python
// (Linux side) renders every picture and sends it over the Bridge.
//
// Frames are stored in "slots" in the microcontroller's RAM:
//  - Python sends a frame as 16 pages of 128 bytes (hc_page), then shows it (hc_show).
//  - For animations, Python uploads many slots once, then hc_play plays them
//    locally at full speed, with no more data over the Bridge.
//
// Wiring: SCK D13, MOSI D11, CS D10, DC D9, RES D8, VCC 3.3V, GND GND
// Needs the U8g2 library (add it in App Lab).

#include <Arduino_RouterBridge.h>
#include <U8g2lib.h>
#include <SPI.h>
#include <vector>

// Python handles mirroring/flipping, so the display runs unrotated here.
U8G2_SH1107_128X128_F_4W_HW_SPI u8g2(U8G2_R0, /*cs=*/10, /*dc=*/9, /*reset=*/8);
// U8G2_SH1107_128X128_F_4W_SW_SPI u8g2(U8G2_R0, /*clock=*/13, /*data=*/11, /*cs=*/10, /*dc=*/9, /*reset=*/8);

const uint8_t DISPLAY_OFFSET = 96;   // found with the calibration sketch ("A96")
const int FRAME_BYTES = 2048;        // 128 x 128 pixels, 1 bit each
const int PAGE_BYTES = 128;          // one page = 8 pixel rows
const int PAGES = 16;

// Animation memory. 30 frames = 60 KB of RAM. If the app fails to start,
// lower this number (for example to 16).
const int MAX_FRAMES = 30;
static uint8_t frames[MAX_FRAMES][FRAME_BYTES];

// Playback state
bool playing = false;
int playFirst = 0, playCount = 0, playIndex = 0;
int loopsLeft = 0;                  // 0 = loop forever
unsigned long frameMs = 40, lastFrame = 0;

void pushSlot(int slot) {
  memcpy(u8g2.getBufferPtr(), frames[slot], FRAME_BYTES);
  u8g2.sendBuffer();
}

// ---- Functions Python can call ----

int hc_ping() { return MAX_FRAMES; }

// Store one page (128 bytes) of a frame.
int hc_page(int slot, int page, std::vector<uint8_t> data) {
  if (slot < 0 || slot >= MAX_FRAMES || page < 0 || page >= PAGES) return -1;
  size_t n = min(data.size(), (size_t)PAGE_BYTES);
  memcpy(&frames[slot][page * PAGE_BYTES], data.data(), n);
  return (int)n;
}

// Show one stored frame (stops any animation).
int hc_show(int slot) {
  if (slot < 0 || slot >= MAX_FRAMES) return -1;
  playing = false;
  pushSlot(slot);
  return 0;
}

// Play slots first .. first+count-1 at fps. loops = 0 means forever.
int hc_play(int first, int count, int fps, int loops) {
  if (first < 0 || count < 1 || first + count > MAX_FRAMES || fps < 1) return -1;
  playFirst = first; playCount = count; playIndex = 0;
  frameMs = 1000UL / (unsigned long)fps;
  loopsLeft = loops;
  lastFrame = 0;
  playing = true;
  return 0;
}

int hc_stop() { playing = false; return 0; }

int hc_contrast(int value) { u8g2.setContrast((uint8_t)constrain(value, 0, 255)); return 0; }

int hc_clear() {
  playing = false;
  u8g2.clearBuffer();
  u8g2.sendBuffer();
  return 0;
}

void setup() {
  u8g2.begin();
  u8g2.sendF("ca", 0xD3, DISPLAY_OFFSET);
  u8g2.setContrast(255);
  u8g2.clearBuffer();
  u8g2.sendBuffer();

  Bridge.begin();
  // provide_safe: these run between loop() passes, so they never clash with playback.
  Bridge.provide_safe("hc_ping", hc_ping);
  Bridge.provide_safe("hc_page", hc_page);
  Bridge.provide_safe("hc_show", hc_show);
  Bridge.provide_safe("hc_play", hc_play);
  Bridge.provide_safe("hc_stop", hc_stop);
  Bridge.provide_safe("hc_contrast", hc_contrast);
  Bridge.provide_safe("hc_clear", hc_clear);
}

void loop() {
  // Keep loop() short: Bridge calls only run between passes.
  if (!playing) return;
  unsigned long now = millis();
  if (lastFrame != 0 && now - lastFrame < frameMs) return;
  lastFrame = now;
  pushSlot(playFirst + playIndex);
  playIndex++;
  if (playIndex >= playCount) {
    playIndex = 0;
    if (loopsLeft > 0 && --loopsLeft == 0) playing = false;
  }
}
