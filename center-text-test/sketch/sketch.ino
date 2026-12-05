// HoloCube: centered text test (mirrored + upside down for the beam-splitter cube)
// Wiring: SCK D13, MOSI D11, CS D10, DC D9, RES D8, VCC 3.3V, GND GND
// Needs the U8g2 library.

#include <U8g2lib.h>
#include <SPI.h>

// ---- Change your text here ----
const char *MESSAGE = "Hello!";
// --------------------------------

// ---- Font type and size ----
// In U8g2 the size is part of the font name: pick one line below.
// The number is the height in pixels. Keep the text under ~112 px wide
// so it fits inside the 25 mm cube.
//
//   Digital / modern:   u8g2_font_logisoso16_tr  ...20, 24, 28, 32, 38, 42
//   Clean sans (bold):  u8g2_font_helvB08_tr     ...10, 12, 14, 18, 24
//   Rounded sans:       u8g2_font_fub11_tr       ...14, 17, 20, 25, 30
//   Serif (bold):       u8g2_font_ncenB08_tr     ...10, 12, 14, 18, 24
//   Times (bold):       u8g2_font_timB08_tr      ...10, 12, 14, 18, 24
//   Typewriter (bold):  u8g2_font_courB08_tr     ...10, 12, 14, 18, 24
//   Pixel / retro:      u8g2_font_6x10_tr, u8g2_font_7x13_tr,
//                       u8g2_font_9x15_tr, u8g2_font_10x20_tr
//   Programmer:         u8g2_font_profont12_tr   ...15, 17, 22, 29
//
// Example: change to u8g2_font_helvB18_tr for clean bold text, 18 px tall.
const uint8_t *FONT = u8g2_font_logisoso24_tr;

// true  = ignore FONT and automatically use the biggest font that fits
// false = always use FONT above
const bool AUTO_FIT = false;
// ------------------------------

// ---- Position fine-tuning ----
// Negative X_SHIFT moves the text left, positive moves it right.
// Negative Y_SHIFT moves it up, positive moves it down (as seen on the screen).
const int X_SHIFT = 0;
const int Y_SHIFT = 0;
// Set to true to draw a thin border around the whole screen, so you can
// check that all four edges are visible. Set back to false afterwards.
const bool SHOW_BORDER = false;
// ------------------------------

// Mirrored + upside down (= flipped top to bottom) for the cube.
// Hardware SPI (fast). If only the fallback sketch worked for you,
// comment this line out and uncomment the software SPI line below.
U8G2_SH1107_128X128_F_4W_HW_SPI u8g2(U8G2_MIRROR_VERTICAL, /*cs=*/10, /*dc=*/9, /*reset=*/8);
// U8G2_SH1107_128X128_F_4W_SW_SPI u8g2(U8G2_MIRROR_VERTICAL, /*clock=*/13, /*data=*/11, /*cs=*/10, /*dc=*/9, /*reset=*/8);

// Used only when AUTO_FIT is true: largest to smallest, the biggest that fits wins.
const uint8_t *FONTS[] = {
  u8g2_font_logisoso32_tr,
  u8g2_font_logisoso24_tr,
  u8g2_font_ncenB18_tr,
  u8g2_font_ncenB14_tr,
  u8g2_font_ncenB10_tr,
  u8g2_font_6x10_tr
};
const int FONT_COUNT = sizeof(FONTS) / sizeof(FONTS[0]);

void drawCentered(const char *text) {
  u8g2.clearBuffer();
  if (AUTO_FIT) {
    for (int i = 0; i < FONT_COUNT; i++) {
      u8g2.setFont(FONTS[i]);
      if (u8g2.getStrWidth(text) <= 112 || i == FONT_COUNT - 1) break;
    }
  } else {
    u8g2.setFont(FONT);
  }
  int w = u8g2.getStrWidth(text);
  int ascent = u8g2.getAscent();
  int descent = u8g2.getDescent();   // negative number
  int x = (128 - w) / 2;
  int y = (128 + ascent + descent) / 2;  // baseline that centres the text vertically
  u8g2.drawStr(x + X_SHIFT, y + Y_SHIFT, text);
  if (SHOW_BORDER) u8g2.drawFrame(0, 0, 128, 128);
  u8g2.sendBuffer();
}

void setup() {
  u8g2.begin();
  // Fix for this SH1107 module: without it the picture wraps around.
  // Found with the calibration sketch (setting "A96": display offset 96).
  u8g2.sendF("ca", 0xD3, 96);
  u8g2.setContrast(255);
  drawCentered(MESSAGE);
}

void loop() {
  // Gentle "breathing" brightness so it looks alive in the cube.
  for (int c = 255; c >= 40; c -= 5) { u8g2.setContrast(c); delay(20); }
  for (int c = 40; c <= 255; c += 5) { u8g2.setContrast(c); delay(20); }
}
