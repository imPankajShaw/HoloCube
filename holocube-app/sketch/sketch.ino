// HoloCube display engine (STM32 side of the Arduino UNO Q)
//
// Upload this once. It never needs changing for new content: Python
// (Linux side) renders every picture and sends it over the Bridge.
//
// Frames are stored in "slots" in the microcontroller's RAM:
//  - Python sends a frame as 16 pages of 128 bytes (hc_page), then shows it (hc_show).
//  - For animations, Python uploads many slots once, then hc_play plays them
//    locally at full speed, with no more data over the Bridge.
//  - For lyrics, Python sends one frame with the words and hc_fx draws floating
//    notes and sparkles around them here on the board (also no extra Bridge data).
//
// Wiring: SCK D13, MOSI D11, CS D10, DC D9, RES D8, VCC 3.3V, GND GND
// Needs the U8g2 library (add it in App Lab).

#include <Arduino_RouterBridge.h>
#include <U8g2lib.h>
#include <SPI.h>
#include <vector>
#include <Arduino_LED_Matrix.h>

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

// ---- Lyrics animation, drawn here on the board ----
// Coordinates are "as seen in the cube" (before the flips Python applies);
// fxPlot converts them. Particles hide behind the words (with a 2 px gap).
bool fxOn = false;
int fxSlot = 0, fxMode = 1;                 // 1 = notes and sparkles, 2 = twinkling stars
bool fxFlipTB = false, fxFlipLR = false, fxInvert = false;
int fxL = 64, fxT = 64, fxR = 64, fxB = 64; // where the words are
static uint8_t fxMask[FRAME_BYTES];
unsigned long lastFx = 0;
const unsigned long FX_MS = 50;             // 20 frames per second
const int VIS_MIN = 5, VIS_MAX = 122;       // visible area inside the cube

enum { P_NONE, P_NOTE, P_NOTE2, P_SPARK, P_DUST, P_BURST };
struct Particle { uint8_t kind; float x, y, vx, vy, phase; int16_t age, life; };
const int MAX_P = 24;
Particle parts[MAX_P];

static const char *NOTE1[] = {"...X..", "...XX.", "...X.X", "...X..", "...X..", ".XXX..", "XXXX..", ".XX..."};
static const char *NOTE2[] = {"..XXXXXX", "..X....X", "..X....X", "..X....X", ".XX...XX", "XXX..XXX", ".X....X."};

float frand(float a, float b) { return a + (b - a) * (random(10000) / 10000.0f); }

void fxPlot(int x, int y) {
  if (x < VIS_MIN || x > VIS_MAX || y < VIS_MIN || y > VIS_MAX) return;
  int bx = fxFlipLR ? 127 - x : x;
  int by = fxFlipTB ? 127 - y : y;
  int i = (by >> 3) * 128 + bx;
  uint8_t bit = 1 << (by & 7);
  if (fxMask[i] & bit) return;
  u8g2.getBufferPtr()[i] |= bit;
}

void fxSprite(const char **rows, int n, int x, int y) {
  for (int r = 0; r < n; r++)
    for (int c = 0; rows[r][c]; c++)
      if (rows[r][c] == 'X') fxPlot(x + c, y + r);
}

// size 0 = dot, 1 = small plus, 2-3 = star with longer arms
void fxSparkle(int x, int y, int size) {
  fxPlot(x, y);
  for (int a = 1; a <= size; a++) {
    fxPlot(x + a, y); fxPlot(x - a, y); fxPlot(x, y + a); fxPlot(x, y - a);
  }
  if (size >= 2) { fxPlot(x + 1, y + 1); fxPlot(x - 1, y - 1); fxPlot(x + 1, y - 1); fxPlot(x - 1, y + 1); }
}

bool nearText(float x, float y, int pad) {
  return x >= fxL - pad && x <= fxR + pad && y >= fxT - pad && y <= fxB + pad;
}

int countKind(uint8_t kind) {
  int n = 0;
  for (auto &p : parts) if (p.kind == kind) n++;
  return n;
}

Particle *freeParticle() {
  for (auto &p : parts) if (p.kind == P_NONE) return &p;
  return nullptr;
}

void spawn(uint8_t kind) {
  Particle *p = freeParticle();
  if (!p) return;
  p->kind = kind; p->age = 0; p->phase = frand(0, 6.28f); p->vx = 0; p->vy = 0;
  if (kind == P_NOTE || kind == P_NOTE2) {          // rises from the bottom, swaying
    p->x = frand(10, 108); p->y = VIS_MAX + 2;
    p->vy = -frand(0.35f, 0.6f); p->life = 600;
  } else if (kind == P_SPARK) {                     // twinkles in an empty spot
    for (int tries = 0; tries < 10; tries++) {
      p->x = frand(9, 118); p->y = frand(9, 118);
      if (!nearText(p->x, p->y, 4)) break;
    }
    p->life = (int16_t)frand(16, 32);
  } else if (kind == P_DUST) {                      // tiny specks drifting up
    p->x = frand(8, 119); p->y = frand(20, VIS_MAX);
    p->vx = frand(-0.06f, 0.06f); p->vy = -frand(0.08f, 0.25f);
    p->life = (int16_t)frand(120, 260);
  }
}

// A little burst of sparkles flying out from the words when a new line arrives
void fxBurst() {
  float cx = (fxL + fxR) / 2.0f, cy = (fxT + fxB) / 2.0f;
  for (int k = 0; k < 8; k++) {
    Particle *p = freeParticle();
    if (!p) return;
    float a = k * 0.785f + frand(-0.3f, 0.3f);
    float rx = (fxR - fxL) / 2.0f + 3, ry = (fxB - fxT) / 2.0f + 3;
    p->kind = P_BURST; p->age = 0; p->life = 14;
    p->x = cx + cosf(a) * rx; p->y = cy + sinf(a) * ry;
    p->vx = cosf(a) * 1.1f; p->vy = sinf(a) * 1.1f;
  }
}

void fxFrame() {
  uint8_t *buf = u8g2.getBufferPtr();
  memcpy(buf, frames[fxSlot], FRAME_BYTES);
  if (fxInvert) for (int i = 0; i < FRAME_BYTES; i++) buf[i] ^= 0xFF;   // work with lit = 1

  // new particles
  int maxNotes = fxMode == 1 ? 3 : 0, maxSpark = fxMode == 1 ? 4 : 8, maxDust = fxMode == 1 ? 5 : 8;
  if (countKind(P_NOTE) + countKind(P_NOTE2) < maxNotes && random(18) == 0) spawn(random(3) ? P_NOTE : P_NOTE2);
  if (countKind(P_SPARK) < maxSpark && random(fxMode == 1 ? 9 : 5) == 0) spawn(P_SPARK);
  if (countKind(P_DUST) < maxDust && random(18) == 0) spawn(P_DUST);

  for (auto &p : parts) {
    if (p.kind == P_NONE) continue;
    p.age++;
    p.x += p.vx; p.y += p.vy;
    if (p.age > p.life || p.y < -12) { p.kind = P_NONE; continue; }
    float t = (float)p.age / p.life;
    switch (p.kind) {
      case P_NOTE:
      case P_NOTE2: {
        int x = (int)(p.x + 4 * sinf(p.phase + p.age * 0.07f));
        if (p.kind == P_NOTE) fxSprite(NOTE1, 8, x, (int)p.y);
        else fxSprite(NOTE2, 7, x, (int)p.y);
        break;
      }
      case P_SPARK: {
        int size = (int)(3.4f * (1 - fabsf(2 * t - 1)));   // grows, then shrinks
        fxSparkle((int)p.x, (int)p.y, size);
        break;
      }
      case P_DUST:
        if (((p.age >> 2) + (int)(p.phase * 3)) % 9 != 0) fxPlot((int)p.x, (int)p.y);   // shimmer
        break;
      case P_BURST:
        fxSparkle((int)p.x, (int)p.y, t < 0.35f ? 2 : t < 0.7f ? 1 : 0);
        break;
    }
  }

  if (fxInvert) for (int i = 0; i < FRAME_BYTES; i++) buf[i] ^= 0xFF;
  u8g2.sendBuffer();
}

// Mask = the words grown by 2 pixels, so particles pass behind them with a gap.
void fxMakeMask() {
  static uint8_t col[FRAME_BYTES];
  const uint8_t *src = frames[fxSlot];
  uint8_t flip = fxInvert ? 0xFF : 0;
  for (int pg = 0; pg < 16; pg++)
    for (int x = 0; x < 128; x++) {
      uint32_t up = pg > 0 ? (uint8_t)(src[(pg - 1) * 128 + x] ^ flip) : 0;
      uint32_t me = (uint8_t)(src[pg * 128 + x] ^ flip);
      uint32_t dn = pg < 15 ? (uint8_t)(src[(pg + 1) * 128 + x] ^ flip) : 0;
      uint32_t c = up | (me << 8) | (dn << 16);
      c |= (c << 1) | (c >> 1) | (c << 2) | (c >> 2);
      col[pg * 128 + x] = (c >> 8) & 0xFF;
    }
  for (int pg = 0; pg < 16; pg++)
    for (int x = 0; x < 128; x++) {
      uint8_t m = 0;
      for (int dx = -2; dx <= 2; dx++) {
        int xx = x + dx;
        if (xx >= 0 && xx < 128) m |= col[pg * 128 + xx];
      }
      fxMask[pg * 128 + x] = m;
    }
}

void pushSlot(int slot) {
  memcpy(u8g2.getBufferPtr(), frames[slot], FRAME_BYTES);
  u8g2.sendBuffer();
}

// ---- Functions Python can call ----

int hc_ping() { return MAX_FRAMES; }
int hc_version() { return 3; }   // 2 = has hc_fx, 3 = has LED matrix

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
  fxOn = false;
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
  fxOn = false;
  playing = true;
  return 0;
}

// Show a stored frame with the lyrics animation around it.
// opts: bits 0-3 mode (1 notes and sparkles, 2 stars), bit 4 flip top/bottom,
//       bit 5 flip left/right, bit 6 invert.
// lt = left * 256 + top, rb = right * 256 + bottom: where the words are.
int hc_fx(int slot, int opts, int lt, int rb) {
  if (slot < 0 || slot >= MAX_FRAMES) return -1;
  playing = false;
  fxSlot = slot;
  fxMode = opts & 15;
  fxFlipTB = opts & 16; fxFlipLR = opts & 32; fxInvert = opts & 64;
  fxL = (lt >> 8) & 255; fxT = lt & 255; fxR = (rb >> 8) & 255; fxB = rb & 255;
  fxMakeMask();
  if (!fxOn) {                       // starting fresh: begin with a few already floating
    for (auto &p : parts) p.kind = P_NONE;
    for (int k = 0; k < 4; k++) spawn(P_DUST);
    for (int k = 0; k < 2; k++) spawn(P_SPARK);
    if (fxMode == 1) {
      Particle *n = freeParticle();
      spawn(P_NOTE);
      if (n) n->y = frand(40, 110);  // one note already on its way up
    }
  }
  fxBurst();
  fxOn = true;
  lastFx = 0;
  return 0;
}

int hc_stop() { playing = false; fxOn = false; return 0; }

int hc_contrast(int value) { u8g2.setContrast((uint8_t)constrain(value, 0, 255)); return 0; }

int hc_clear() {
  playing = false;
  fxOn = false;
  u8g2.clearBuffer();
  u8g2.sendBuffer();
  return 0;
}

// ---------------- Built-in 8x13 LED matrix (lights up the box) ----------------
// Modes: 0 off, 1 glow (idle), 2 beat (music playing, no audio data),
//        3 spectrum (music playing, band levels sent from the phone).
Arduino_LED_Matrix matrix;
const int MX_W = 13, MX_H = 8;
uint8_t mxFrame[MX_W * MX_H];
int ledMode = 1;
int ledMax = 7;                       // brightness 0..7
float bars[MX_W];                     // current bar heights (0..8)
float targets[MX_W];                  // heights from the phone (spectrum mode)
unsigned long lastLed = 0, lastLevels = 0, nextKick = 0;
float flash = 0;                      // brief flash on each new lyric line

inline void mxSet(int x, int y, int v) {
  if (x >= 0 && x < MX_W && y >= 0 && y < MX_H) mxFrame[y * MX_W + x] = (uint8_t)constrain(v, 0, 7);
}

void ledGlow(unsigned long now) {
  // slow diagonal wave that "breathes", never fully dark
  float t = now / 1000.0f;
  for (int y = 0; y < MX_H; y++)
    for (int x = 0; x < MX_W; x++) {
      float w = (sinf(t * 1.3f - (x + y) * 0.45f) + 1) * 0.5f;
      float b = (sinf(t * 0.6f) + 1) * 0.25f + 0.5f;
      mxSet(x, y, (int)(1 + w * b * (ledMax - 1) + 0.5f));
    }
}

void ledBars(unsigned long now, bool fromPhone) {
  if (!fromPhone && now >= nextKick) {
    // no audio data: make up a lively equalizer that kicks every ~0.3 s
    for (int x = 0; x < MX_W; x++) {
      float centre = 1.0f - fabsf(x - 6) / 8.0f;     // a bit taller in the middle
      targets[x] = random(2, 9) * (0.55f + 0.45f * centre);
    }
    nextKick = now + random(220, 420);
  }
  for (int x = 0; x < MX_W; x++) {
    if (targets[x] > bars[x]) bars[x] = targets[x];  // jump up
    else bars[x] = max(0.0f, bars[x] - (fromPhone ? 0.6f : 0.45f));  // fall slowly
    if (!fromPhone) targets[x] *= 0.8f;
  }
  for (int y = 0; y < MX_H; y++)
    for (int x = 0; x < MX_W; x++) {
      int h = (int)(bars[x] + 0.5f);
      int row = MX_H - 1 - y;                         // 0 = bottom
      int v = 0;
      if (row < h) v = (row == h - 1) ? ledMax : max(1, ledMax - 2 - (h - 1 - row) / 2);
      v = max(v, (int)(flash * ledMax));
      mxSet(x, y, v);
    }
  flash = max(0.0f, flash - 0.25f);
}

void ledTick(unsigned long now) {
  if (now - lastLed < 33) return;                     // ~30 updates a second
  lastLed = now;
  if (ledMode == 0 || ledMax == 0) memset(mxFrame, 0, sizeof(mxFrame));
  else if (ledMode == 1) ledGlow(now);
  else ledBars(now, ledMode == 3 && now - lastLevels < 1000);
  matrix.draw(mxFrame);
}

int hc_led_mode(int mode, int brightness) {
  ledMode = constrain(mode, 0, 3);
  ledMax = constrain(brightness, 0, 7);
  return 0;
}

// 13 band levels, 0..8 each, from the phone's audio analysis
int hc_led_levels(std::vector<uint8_t> levels) {
  for (int x = 0; x < MX_W && x < (int)levels.size(); x++) targets[x] = min(8, (int)levels[x]);
  lastLevels = millis();
  return 0;
}

int hc_led_pulse() { flash = 0.8f; nextKick = 0; return 0; }

void setup() {
  u8g2.begin();
  u8g2.sendF("ca", 0xD3, DISPLAY_OFFSET);
  u8g2.setContrast(255);
  u8g2.clearBuffer();
  u8g2.sendBuffer();

  matrix.begin();
  matrix.setGrayscaleBits(3);
  matrix.clear();

  Bridge.begin();
  // provide_safe: these run between loop() passes, so they never clash with playback.
  Bridge.provide_safe("hc_ping", hc_ping);
  Bridge.provide_safe("hc_version", hc_version);
  Bridge.provide_safe("hc_page", hc_page);
  Bridge.provide_safe("hc_show", hc_show);
  Bridge.provide_safe("hc_play", hc_play);
  Bridge.provide_safe("hc_fx", hc_fx);
  Bridge.provide_safe("hc_stop", hc_stop);
  Bridge.provide_safe("hc_contrast", hc_contrast);
  Bridge.provide_safe("hc_clear", hc_clear);
  Bridge.provide_safe("hc_led_mode", hc_led_mode);
  Bridge.provide_safe("hc_led_levels", hc_led_levels);
  Bridge.provide_safe("hc_led_pulse", hc_led_pulse);
}

void loop() {
  // Keep loop() short: Bridge calls only run between passes.
  unsigned long now = millis();
  ledTick(now);
  if (fxOn) {
    if (lastFx == 0 || now - lastFx >= FX_MS) { lastFx = now; fxFrame(); }
    return;
  }
  if (!playing) return;
  if (lastFrame != 0 && now - lastFrame < frameMs) return;
  lastFrame = now;
  pushSlot(playFirst + playIndex);
  playIndex++;
  if (playIndex >= playCount) {
    playIndex = 0;
    if (loopsLeft > 0 && --loopsLeft == 0) playing = false;
  }
}
