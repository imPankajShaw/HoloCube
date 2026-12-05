// HoloCube: centered text test (mirrored + upside down for the beam-splitter cube)
// Wiring: SCK D13, MOSI D11, CS D10, DC D9, RES D8, VCC 3.3V, GND GND
// Needs the U8g2 library.

#include <U8g2lib.h>
#include <SPI.h>

// ---- Change your text here ----
const char *MESSAGE = "Hello!";
// --------------------------------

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

// Fonts from largest to smallest: the biggest one that fits is used.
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
  for (int i = 0; i < FONT_COUNT; i++) {
    u8g2.setFont(FONTS[i]);
    if (u8g2.getStrWidth(text) <= 112 || i == FONT_COUNT - 1) break;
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
