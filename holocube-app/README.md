# HoloCube app

Arduino UNO Q + 1.5" SH1107 128x128 SPI OLED + 25 mm beam-splitter cube.

- `sketch/sketch.ino`: display engine for the STM32. Stores frames and plays animations. Needs the **U8g2** library.
- `python/main.py`: Linux side. Serves the phone page, renders everything with Pillow, sends frames over the Bridge.
- `assets/`: the phone page (`index.html`, `app.js`, `style.css`, `libs/`).

## Use it

Full guide, wiring and the 3D-printed stand: see the [main README](../README.md).

1. Run the app from App Lab.
2. On your phone (same Wi-Fi), open `http://<board-ip>:7000`.
3. Switch modes on and off with the toggles. If several of Image, Animation, Text and Drawing are on, they take turns
   ("Switch every" in Settings). Notifications pop up over everything; lyrics take over while the song plays.

## Modes
- **Clock** (on by default): vintage analog dial and digital clock with date and outside temperature (Open-Meteo).
- **Text**: live. It shows on the cube as you type, auto-sized and wrapped to fit. Once it is too long, it scrolls up
  a line at a time (the top line slides out, the new one comes in at the bottom). When you stop typing, the cube reads
  long text through from the top. "Show from start" does the same right away.
- **Image**: any photo or picture, converted with the "Picture style" setting: Solid (default, no dots), Outline, or Shading.
- **Animation / video**: animated GIFs, or short videos (the phone grabs up to 29 frames). The board plays them at full speed.
- **Drawing**: draw on the phone, it appears live.
- **Song lyrics**: pick a song on the phone and a timed `.lrc` lyrics file (or paste one). The song plays on the phone and
  each line appears on the cube in time. Use "Timing" to nudge lyrics earlier or later. "Animation" adds floating
  music notes and sparkles (or twinkling stars) around the words. The sketch draws them at 20 frames per second, so
  only one picture per lyric line goes over the Bridge.
- **LED matrix**: the UNO Q's LEDs pulse with the music during lyrics or animations and glow softly otherwise
  (on/off and brightness in Settings).
- **Notifications**: type a title and message; it shows for a few seconds. (A web page can't read your phone's own
  notifications; that would need an extra app such as Tasker.)

## Settings
- Sketch: `DISPLAY_OFFSET = 96` (from the calibration sketch), `MAX_FRAMES = 30` (lower if the app fails to start).
- Page: brightness, flip top/bottom, flip left/right, invert, photo shading, switch interval.

`assets/libs/` (socket.io client and arduino.js) come from Arduino's app-bricks-examples (MPL-2.0 / MIT).
