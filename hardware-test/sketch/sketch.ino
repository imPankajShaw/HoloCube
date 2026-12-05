// HoloCube step 1: OLED + cube test
// Arduino UNO Q (STM32 side) + 1.5" SH1107 128x128 SPI OLED
// Wiring: SCK D13, MOSI D11, CS D10, DC D9, RES D8, VCC 3.3V, GND GND
// Needs the U8g2 library (add it in App Lab: sketch libraries).

#include <U8g2lib.h>
#include <SPI.h>

// Hardware SPI: rotation, CS, DC, RESET
U8G2_SH1107_128X128_F_4W_HW_SPI u8g2(U8G2_R0, /*cs=*/10, /*dc=*/9, /*reset=*/8);

const int LED = LED_BUILTIN;
unsigned long lastSwitch = 0;
int page = 0;

void drawPattern(const char *label) {
  u8g2.clearBuffer();
  u8g2.drawFrame(0, 0, 128, 128);              // outer border: checks edges/offset
  u8g2.drawLine(0, 0, 127, 127);
  u8g2.drawLine(127, 0, 0, 127);
  u8g2.drawCircle(64, 64, 30);
  u8g2.setFont(u8g2_font_6x10_tf);
  u8g2.drawStr(4, 12, "HoloCube");            // top-left: checks orientation
  u8g2.drawStr(4, 124, label);
  u8g2.drawBox(112, 4, 12, 12);               // filled square, top-right
  u8g2.sendBuffer();
}

void setup() {
  pinMode(LED, OUTPUT);
  u8g2.begin();
  u8g2.setContrast(255);
}

void loop() {
  // Switch every 3 s between normal and mirrored, so you can see which reads
  // correctly through the beam-splitter cube.
  if (millis() - lastSwitch > 3000) {
    lastSwitch = millis();
    page = (page + 1) % 2;
    if (page == 0) {
      u8g2.setDisplayRotation(U8G2_R0);
      drawPattern("normal");
    } else {
      u8g2.setDisplayRotation(U8G2_MIRROR);
      drawPattern("mirrored");
    }
    digitalWrite(LED, page);  // blink: proves the sketch is running
  }
}
