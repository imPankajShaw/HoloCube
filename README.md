# HoloCube

A small "hologram" display: a 1.5" OLED shines up into a 25 mm beam-splitter cube, so pictures, animations,
text and song lyrics seem to float inside the glass. An **Arduino UNO Q** drives it, and you control everything
from a web page on your phone. The UNO Q's built-in LED matrix lights the box and moves with the music.

![Stand, front view](stand/preview_assembly_front.png)

## Contents

- [What it can do](#what-it-can-do)
- [Parts](#parts)
- [Hardware setup](#hardware-setup)
- [Software setup](#software-setup)
- [Test sketches (first bring-up)](#test-sketches-first-bring-up)
- [Install and run the HoloCube app](#install-and-run-the-holocube-app)
- [Using the phone page](#using-the-phone-page)
- [LED matrix](#led-matrix)
- [3D-printed stand](#3d-printed-stand)
- [How it works](#how-it-works)
- [Configuration reference](#configuration-reference)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)
- [Credits and licences](#credits-and-licences)

## What it can do

Each mode has its own on/off switch on the phone page.

| Mode | What you get |
|---|---|
| **Clock** (default) | A vintage analog dial (Roman numerals, minute track, moon-tipped hands) that takes turns with a digital clock, plus the date and the outside temperature. |
| **3D shapes** | 24 animated patterns: turning, floating wireframe shapes (cube, 4D hypercube, atom, DNA…), scenes (world globe with real coastlines, rain, shooting stars), animal DNA (rat, elephant, tiger, dog, horse) and 3D-printing timelapses. Pick one, or play them all in turn. |
| **Text** | Live text: it appears on the cube as you type, auto-sized and wrapped. Long text scrolls up line by line. |
| **Image** | Any photo or picture, converted to clean black and white (Solid, Outline or Shading style). |
| **Animation / video** | Animated GIFs or short videos (up to 29 frames), played by the board at full speed. |
| **Drawing** | Draw with your finger on the phone, it appears live in the cube. |
| **Song lyrics** | Synced lyrics, line by line, with floating music notes or twinkling stars around the words. The song can be a file on your phone, a YouTube video in the page, or any other app (Spotify, YouTube Music…). Lyrics are found automatically on lrclib.net. Hindi, Tamil, Kannada, Malayalam, German, Spanish and mixed-language lines work. |
| **Notifications** | Type a title and message; it pops up over everything for a few seconds. |
| **LED matrix** | The 8 × 13 LEDs on the UNO Q pulse with the music during lyrics or animations, and glow softly otherwise. |

When several of Clock, 3D shapes, Image, Animation, Text and Drawing are on, they take turns. Notifications interrupt everything,
and lyrics take over while a song plays.

## Parts

| Part | Notes |
|---|---|
| Arduino UNO Q | The 2 GB or 4 GB model. Has a Linux side (Qualcomm) and a microcontroller side (STM32) on one board. |
| 1.5" OLED, SH1107, 128 × 128, SPI | Tested with the Hailege module (7 pins: GND, VCC, SCL, SDA, RES, DC, CS). |
| Beam-splitter cube, 25 × 25 × 25 mm | Any "holographic" prism cube. A bigger cube shows more of the screen. |
| 7 jumper wires (female–female or female–male) | About 10–15 cm. Longer if they run down the stand's pillar. |
| USB-C **data** cable | Charge-only cables power the board, but the laptop can't talk to it. |
| USB-C power supply | 5 V, 3 A recommended once the board runs on its own. |
| Optional: 3D-printed stand, 4 × M3 × 6 screws | See [3D-printed stand](#3d-printed-stand). |

## Hardware setup

### 1. Wire the OLED to the UNO Q

The display uses hardware SPI on the UNO Q's Arduino header (the STM32 side).

| OLED pin | UNO Q pin | What it does |
|---|---|---|
| GND | GND | Ground |
| VCC | **3.3V** | Power. Use 3.3 V, not 5 V. |
| SCL (SCK, CLK) | D13 | SPI clock |
| SDA (MOSI, DIN) | D11 | SPI data |
| RES (RST) | D8 | Reset |
| DC (A0) | D9 | Data / command select |
| CS | D10 | Chip select |

```
 OLED module                 UNO Q header
 ┌───────────┐
 │ GND  ─────┼────────────── GND
 │ VCC  ─────┼────────────── 3.3V
 │ SCL  ─────┼────────────── D13
 │ SDA  ─────┼────────────── D11
 │ RES  ─────┼────────────── D8
 │ DC   ─────┼────────────── D9
 │ CS   ─────┼────────────── D10
 └───────────┘
```

The SDA/SCL labels on these modules mean SPI here, not I²C. Double-check GND and VCC before you power up.

### 2. Place the cube

Lay the OLED face up and put the cube on the middle of the screen. Look into the cube from the side: the
picture appears floating in the middle. The cube reflects the image, so the software flips it top to bottom.
This is already set up (the "Flip top/bottom" setting is on by default).

A 25 mm cube only shows the middle of the 128 × 128 screen. The app keeps everything inside a centred
118 × 118 pixel area for that reason.

### 3. Power

While you develop, power the board from the laptop over USB-C. In the finished box, use a 5 V USB-C supply
and set the app to start on its own (see [Run without the laptop](#run-without-the-laptop)).

## Software setup

1. Install **Arduino App Lab** on your computer: <https://www.arduino.cc/en/software> (Windows, macOS, Linux).
2. Connect the UNO Q with a USB-C data cable and open App Lab. On first connection App Lab sets up the board:
   it asks for a board name and password, connects it to your Wi-Fi and updates the board's Linux system.
   The first update can take 10–30 minutes. Don't unplug the board while it runs. If it gets interrupted,
   unplug the board, plug it in again and reopen App Lab, which offers the update again.
3. **Linux only:** if App Lab can see the board but not select it, give your user USB access and log out and in again:
   ```bash
   sudo tee /etc/udev/rules.d/60-arduino-unoq.rules <<'EOF'
   SUBSYSTEMS=="usb", ATTRS{idVendor}=="2341", MODE="0666", GROUP="dialout"
   SUBSYSTEMS=="usb", ATTRS{idVendor}=="05c6", ATTRS{idProduct}=="9008", MODE="0666", GROUP="dialout"
   EOF
   sudo udevadm control --reload-rules && sudo udevadm trigger
   sudo usermod -aG dialout $USER
   ```
4. Once the board is on Wi-Fi, App Lab can also reach it over the network, so the USB cable is optional for
   everyday work.

No other software is needed on the phone. The phone page is a normal web page served by the board.

## Test sketches (first bring-up)

Three small sketches check the wiring and the display before you run the full app. To run one, create a new
app in App Lab, paste the sketch into `sketch/sketch.ino`, add the **U8g2** library (Sketch libraries ›
search "U8g2"), and press Run.

| Folder | Use it to |
|---|---|
| [`hardware-test/`](hardware-test/sketch/sketch.ino) | Check the wiring: a border, crossing lines and text cycle every few seconds, and the board LED blinks. |
| [`offset-calibration/`](offset-calibration/sketch/sketch.ino) | Fix a picture that "wraps around" (the end of the text on one side, the start on the other). It cycles through settings labelled A0 … B96. Note the label that shows the text in one piece. For the Hailege module it is **A96**. |
| [`center-text-test/`](center-text-test/sketch/sketch.ino) | Show a centred message through the cube, with variables at the top for the text, font and size. |

If your module needs a different offset than A96, change `DISPLAY_OFFSET` in `holocube-app/sketch/sketch.ino`
(A = command `0xD3`, the number is the value).

## Install and run the HoloCube app

The app is in [`holocube-app/`](holocube-app). It is a standard App Lab app: a sketch for the STM32, a Python
program for the Linux side, and the phone page.

1. In App Lab, create a new app named `holocube` (or open an existing one).
2. Copy the contents of `holocube-app/` into the app folder, replacing `python/`, `sketch/sketch.ino`,
   `assets/` and `app.yaml`. On the board, apps live in `/home/arduino/ArduinoApps/<name>/`.
3. Make sure the sketch has the **U8g2** library. App Lab writes it into `sketch/sketch.yaml` when you add it,
   so keep the board's own `sketch.yaml` if it already lists U8g2. The LED matrix library comes with the
   board and needs nothing extra.
4. Press **Run**. The first start compiles the sketch and installs the Python packages, which takes a minute
   or two. The cube shows "HoloCube" when it's ready.
5. On your phone, on the same Wi-Fi, open **`http://<board-ip>:7000`**. App Lab shows the board's IP address,
   or use `http://<board-name>.local:7000`.

After changing files, press **Stop** and then **Run**. Changes to the page or Python don't need a recompile, but
Run restarts everything.

### Run without the laptop

In App Lab, click the small arrow next to **Run** and choose **Run at startup**. From then on the board starts
HoloCube by itself whenever it gets power, and you only need the phone.

## Using the phone page

### Clock
The clock is on when the app starts, so the cube always shows something.
- **Style**: "Vintage dial, then digital" (default: the dial for 10 s, then the digital clock for 5 s),
  "Vintage dial only" (temperature under XII, date window above VI), "Dial with digital time below", or "Digital only"
  (big time, a seconds bar, date and temperature with a weather symbol).
- **Town for the temperature**: type your town and press Save. Left empty, the board guesses the location from its
  internet address. The temperature comes from [Open-Meteo](https://open-meteo.com) (free, no account) every 15 minutes.
  The board has no temperature sensor, so this is the outside temperature.
- **Spin**: "LED fan clock" looks like a USB LED clock fan: a dotted rim, dot-matrix 12 / 3 / 6 / 9,
  hands made of LED dots and a round hub, with a gap sweeping round the rim like the blade passing.
  "Hologram rings" (default) draws the vintage dial in rings of light with three dotted blades sweeping round. "Whole dial turns" rotates the face,
  and "Turntable (3D)" turns it round its upright axis. Slow, Medium or Fast speed. The board plays the 24 frames of a turn itself and they are redrawn once a minute
  (the second hand is left out while spinning). "Off" shows a still dial with a second hand.
- **Seconds**, **24-hour**, **°C / °F**.

The clock uses your phone's time zone, which the page sends to the board when you open it.

### 3D shapes
Tap a shape and it appears in the cube, turning and gently floating above a small shadow. Each shape is one seamless
loop of 28 frames that the board plays by itself, so it runs smoothly. **Play all** changes to the next shape every
few seconds (set the time next to it). **Speed** sets how fast they turn (frames per second).

| Shape | What it does |
|---|---|
| Cube, Diamond, Pyramid, Crystal ball, Dodecahedron | Turn on their axes and float up and down. |
| Donut, Globe | A wire torus tumbling, a latitude/longitude globe spinning. |
| 4D hypercube | A tesseract turning in the fourth dimension: the inner cube turns inside out through the outer one. |
| Atom | Three electrons racing round tilted orbits. |
| DNA helix | A double helix with rungs, turning. |
| Cube with moons | Three small cubes orbit a big one. |
| Tunnel | Flying through turning squares. |
| World globe | The Earth turning on its tilted axis, with real coastlines (Natural Earth 1:110m, public domain, stored in `python/worldmap.py`). |
| Rain | Rain from two clouds, splashes and ripples on the ground, and a flash of lightning. |
| Shooting stars | A twinkling sky with meteors streaking across. |
| Animal DNA: Rat, Elephant, Tiger, Dog, Horse | A turning double helix with the animal's silhouette, name and real chromosome count (42, 56, 38, 78, 64). The helix itself looks the same in every animal; its rungs follow a made-up base sequence per animal (solid = A-T, broken = G-C). |
| 3D printing: Vase, Chess pawn, Twisted star, Heart | A timelapse: the nozzle runs round each new layer on the build plate until the object is finished. |

### Text
Type in the box and it appears on the cube as you type, in the biggest size that fits. Once the text is too long,
it scrolls up a line at a time. When you stop typing, the cube reads long text through from the top.
"Show from start" does the same at once. "Auto size" is best, but you can pick Small, Medium, Large or Huge.

### Image
Pick a photo. The board turns it into black and white with the "Picture style" in Settings:
- **Solid** (default): clean shapes, no dots. Best for most pictures.
- **Outline**: a line drawing of the edges.
- **Shading**: dots for grey tones (more detail, but grainy through the cube).

Pictures with a dark background and a bright subject look best. "Black/white cut-off" sets the threshold by hand.

### Animation / video
Choose an animated GIF or a short video. The phone takes up to 29 frames and sends them to the board, which plays
them itself at the speed you set with the Speed slider (1–30 frames per second).

### Drawing
Draw on the canvas with the pen or eraser (thin, medium or thick). The drawing shows up in the cube live.

### Song lyrics
Choose where the song plays:
- **Song file**: an audio file on your phone. It plays in the page. The LED matrix follows the real sound.
- **YouTube**: paste a YouTube link, or type a song name. Searching by name needs a free YouTube Data API key
  (one-time setup, the link is in the page). The key is saved only in your phone's browser. Restrict the key to
  "YouTube Data API v3" in Google Cloud Console. Some videos aren't allowed to play outside YouTube; the
  page skips those and offers others.
- **Other app**: play the song anywhere (Spotify, YouTube Music, a speaker). Find the lyrics, then press **Start**
  at the moment the song starts. The board keeps time by itself, so you can leave the page.

Then get the lyrics: **Find lyrics** searches lrclib.net (free, no account). You can also load your own `.lrc`
file or paste timed lines like `[00:12.30] First line`.

**Play with lyrics** unlocks once the song and the lyrics are ready. To line them up:
- **Tap at first line**: tap at the moment the first line is sung, and the whole song shifts to match.
- **Timing** slider: move lyrics up to 15 s earlier or later.

**Animation** adds floating music notes and sparkles, or twinkling stars, around the words. The board draws
these itself, so it doesn't slow anything down.

Languages: Latin scripts (English, German, Spanish…), Devanagari (Hindi), Tamil, Kannada and Malayalam are
built in, also mixed in one line.

### Notifications
Type a title and message, choose how long, and press Send. It shows over everything. (A web page can't read your
phone's own notifications. That would need an automation app such as Tasker calling the page.)

### Settings
| Setting | What it does |
|---|---|
| Brightness | OLED contrast. |
| Switch every | Seconds between modes when several are on. |
| Flip top/bottom, Flip left/right | Match how the cube reflects. Top/bottom is on by default. |
| Invert | Swap black and white. |
| Picture style, Black/white cut-off | How images are converted (see Image). |
| LED matrix light | Turns the board's LED matrix on or off. |
| LED brightness | 1–7. |

## LED matrix

The UNO Q's 8 × 13 LED matrix lights up the box:

| What is happening | LED pattern |
|---|---|
| Lyrics with a **song file** | Live spectrum: one column per frequency band, from the phone's audio analysis (about 15 updates a second). |
| Lyrics with **YouTube** or **another app** | Beat bars that kick to a steady rhythm and flash on each new lyric line. The page can't read that audio, so these are made up rather than measured. |
| **Animation / video** on screen | Beat bars. |
| Nothing playing | A soft diagonal wave that slowly "breathes", never fully dark. |
| LED switch off | All LEDs off. |

The sketch draws the patterns itself at about 30 frames per second. Python only tells it which pattern to use,
plus the band levels for song files.

## 3D-printed stand

The [`stand/`](stand) folder has a printable case: a base box for the UNO Q, a sliding cover with a phone slot,
and a pillar that holds the OLED with the cube on top.

| Part | Size (mm) | Print |
|---|---|---|
| [`base.stl`](stand/base.stl) | 175 × 95 × 40 | Open side up, no supports. UNO Q bay on M3 standoffs, USB-C cutout at the back, two front speaker slots. |
| [`cover.stl`](stand/cover.stl) | 169 × 92 × 74 | Flat on the bed, no supports. Slides in from the front. Phone slot (90 × 18 mm, 70° lean) with sound holes and a cable hole, back support, and the 70 mm OLED pillar. |
| [`pillar_back.stl`](stand/pillar_back.stl) | 42 × 70 × 3 | Flat, ridges up. Slides into the back of the pillar. |

PLA or PETG, 0.2 mm layers, 3 walls, 20 % infill.

**Assembly**
1. Screw the UNO Q onto the standoffs with 4 × M3 × 6 screws (self-tapping into the 2.6 mm holes).
2. Lay the OLED face up in the groove at the top of the pillar, pins toward the back. Run the wires through the
   slot in the groove floor, down the hollow pillar and into the base, then connect them as in the wiring table.
3. Slide the cover in from the front until it stops. Slide the pillar's back panel down into its rails.
4. Put the cube on the OLED, and the phone in the slot.

Before you print, check `USB_Y_ON_BOARD` (where the USB-C port sits along the board edge) and `OLED_W` /
`OLED_D` (39 × 43 mm) against your parts. All sizes are in the PARAMETERS block of
[`holocube_stand.py`](stand/holocube_stand.py). To regenerate the STLs and previews:

```bash
pip install manifold3d trimesh numpy pillow
python stand/holocube_stand.py
```

More print notes: [`stand/README.md`](stand/README.md).

| | |
|---|---|
| ![Back](stand/preview_assembly_back.png) | ![Side](stand/preview_side.png) |
| ![Base](stand/preview_base.png) | ![Cover](stand/preview_cover.png) |

## How it works

```
 Phone browser ──Wi-Fi (socket.io, port 7000)──▶ UNO Q Linux side (python/main.py)
                                                   │  renders text, pictures, lyrics with Pillow
                                                   │  Bridge (RPC between the two chips)
                                                   ▼
                                                 UNO Q STM32 side (sketch/sketch.ino)
                                                   ├─ SPI ──▶ SH1107 OLED ──▶ cube
                                                   └─ LED matrix
```

- **Phone page** (`assets/`): plain HTML/JS. It sends text, pictures, frames, lyrics timing and audio levels to
  the board, and shows the board's state.
- **Python** (`python/main.py`): runs the web server through App Lab's `web_ui` brick. It decides what should be
  on screen (notification > lyrics > rotating modes), renders a 128 × 128 1-bit frame with Pillow (fonts, word
  wrap, flips, picture styles), and sends it to the sketch. It also looks up lyrics on lrclib.net, keeps time for
  "Other app" lyrics, and chooses the LED pattern.
- **Sketch** (`sketch/sketch.ino`): a small display engine. The Bridge carries small messages, so a frame goes over
  as 16 pages of 128 bytes into RAM slots. Animations are uploaded once and played by the sketch. For lyrics,
  the sketch animates the notes and sparkles around the words itself. It also draws the LED matrix patterns.

Bridge functions the sketch provides:

| Function | Purpose |
|---|---|
| `hc_ping`, `hc_version` | Check the sketch is running; version 3 has the LED matrix. |
| `hc_page`, `hc_show`, `hc_play`, `hc_stop`, `hc_clear` | Upload frames, show one, play an animation. |
| `hc_contrast` | Brightness. |
| `hc_fx` | Lyrics animation around the words. |
| `hc_led_mode`, `hc_led_levels`, `hc_led_pulse` | LED pattern and brightness, spectrum levels, flash. |

## Configuration reference

| Where | Setting | Default |
|---|---|---|
| `sketch/sketch.ino` | `DISPLAY_OFFSET` (SH1107 offset from calibration) | 96 |
| `sketch/sketch.ino` | `MAX_FRAMES` (animation slots in RAM; lower it if the sketch fails to start) | 30 |
| `python/main.py` | `SAFE` visible area inside the cube, pixels | 118 |
| `python/main.py` | `DISPLAY_LAG` lyrics shown this many seconds early | 0.25 |
| `python/main.py` | `TEXT_SIZES`, `TYPING_HOLD`, `READ_HOLD`, `END_HOLD` live text timing | see file |
| Phone page | Everything under Settings, kept on the board while the app runs | |

## Troubleshooting

| Problem | Fix |
|---|---|
| OLED stays dark | Check VCC on 3.3V and GND. Run `hardware-test`. Make sure the U8g2 library is added. |
| Picture is split or wraps around | Run `offset-calibration` and set `DISPLAY_OFFSET`. |
| Text reads upside down or mirrored in the cube | Change Flip top/bottom or Flip left/right in Settings. |
| Edges are cut off | Normal for a 25 mm cube; the app keeps content inside 118 px. |
| Photos are full of white dots | Use Picture style "Solid" or raise the cut-off. |
| Hindi or other scripts show boxes | Make sure `python/fonts/` was copied with the app. |
| App Lab sees the board but can't select it (Linux) | Add the udev rules above, then log out and in. |
| The laptop doesn't see the board on USB at all | Use a USB-C data cable, plug straight into the laptop (not a dock), wait 30 s. |
| Lyrics are early or late | "Tap at first line", or the Timing slider. |
| YouTube video won't play | The uploader blocked embedding. Pick another result or use "Other app". |
| LED matrix stays dark | Check "LED matrix light" in Settings, and that the new sketch compiled (`hc_version` 3). |
| Clock shows no temperature | Check the town name (Clock card shows the error), and that the board is online. |
| Clock shows the wrong time | Open the phone page once so it sends your time zone. |
| Phone page doesn't open | Phone on the same Wi-Fi, address `http://<board-ip>:7000`, app running. |

## Repository layout

```
holocube-app/            the App Lab app
  app.yaml               app name and bricks (web_ui)
  sketch/sketch.ino      STM32 display + LED engine
  sketch/sketch.yaml     board profile (App Lab adds the U8g2 library line)
  python/main.py         Linux side: web server, rendering, lyrics, LED logic
  python/clock_face.py   vintage dial, digital clock, weather lookup
  python/shapes.py       3D shapes, scenes, animal DNA and 3D-printing patterns
  python/worldmap.py     land/sea map for the world globe (Natural Earth, public domain)
  python/fonts/          Noto fonts for Indian scripts (OFL)
  assets/                phone page: index.html, app.js, style.css, libs/
hardware-test/           wiring test sketch
offset-calibration/      display offset finder
center-text-test/        centred text through the cube
stand/                   3D-printed stand: STLs, parametric script, previews
```

## Credits and licences

- Display driver: [U8g2](https://github.com/olikraus/u8g2) (BSD-2-Clause).
- Fonts: Noto Sans (SIL Open Font License, see `holocube-app/python/fonts/OFL.txt`), DejaVu (on the board).
- Lyrics: [LRCLIB](https://lrclib.net), a free synced-lyrics database.
- World map: [Natural Earth](https://www.naturalearthdata.com) 1:110m land (public domain).
- Weather and place search: [Open-Meteo](https://open-meteo.com) (CC BY 4.0). Automatic location: ip-api.com.
- `assets/libs/`: socket.io client and `arduino.js` from Arduino's app-bricks-examples (MPL-2.0 / MIT).
