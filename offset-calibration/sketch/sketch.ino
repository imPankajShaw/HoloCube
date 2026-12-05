// HoloCube: SH1107 offset calibration
// The picture "wraps around" (end of text on one side, start on the other)
// when the display's internal start row doesn't match this module.
// This sketch cycles through the likely settings, 4 seconds each.
// Watch the border: note the label shown when the border is a complete,
// unbroken rectangle and the text is in one piece, then tell Claude.

#include <U8g2lib.h>
#include <SPI.h>

U8G2_SH1107_128X128_F_4W_HW_SPI u8g2(U8G2_MIRROR_VERTICAL, /*cs=*/10, /*dc=*/9, /*reset=*/8);
// U8G2_SH1107_128X128_F_4W_SW_SPI u8g2(U8G2_MIRROR_VERTICAL, /*clock=*/13, /*data=*/11, /*cs=*/10, /*dc=*/9, /*reset=*/8);

// cmd 0xD3 = display offset, cmd 0xDC = display start line
struct Setting { uint8_t cmd; uint8_t value; const char *label; };
const Setting SETTINGS[] = {
  {0xD3, 0,  "A0"}, {0xD3, 32, "A32"}, {0xD3, 64, "A64"}, {0xD3, 96, "A96"},
  {0xDC, 0,  "B0"}, {0xDC, 32, "B32"}, {0xDC, 64, "B64"}, {0xDC, 96, "B96"},
};
const int COUNT = sizeof(SETTINGS) / sizeof(SETTINGS[0]);

void showSetting(int i) {
  // Reset both to 0, then apply the one being tested.
  u8g2.sendF("ca", 0xD3, 0);
  u8g2.sendF("ca", 0xDC, 0);
  u8g2.sendF("ca", SETTINGS[i].cmd, SETTINGS[i].value);

  u8g2.clearBuffer();
  u8g2.drawFrame(0, 0, 128, 128);
  u8g2.drawFrame(2, 2, 124, 124);          // double border, easy to see
  u8g2.setFont(u8g2_font_logisoso32_tr);
  const char *t = SETTINGS[i].label;
  int w = u8g2.getStrWidth(t);
  u8g2.drawStr((128 - w) / 2, 80, t);
  u8g2.setFont(u8g2_font_6x10_tr);
  u8g2.drawStr(40, 24, "HoloCube");
  u8g2.sendBuffer();
}

void setup() {
  u8g2.begin();
  u8g2.setContrast(255);
}

void loop() {
  for (int i = 0; i < COUNT; i++) {
    showSetting(i);
    delay(4000);
  }
}
