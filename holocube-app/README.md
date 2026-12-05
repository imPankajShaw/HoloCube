# HoloCube app (step 2: display pipeline)

- `sketch/sketch.ino`: display engine for the STM32. Upload once; it stores frames and plays animations.
- `python/main.py`: Linux side. Renders text and images with Pillow, sends them over the Bridge, and runs a demo that prints speed measurements.

## Run it in App Lab
1. Create a new app called **HoloCube**.
2. Replace `sketch/sketch.ino` with this sketch and add the **U8g2** library.
3. Replace `python/main.py` with this file.
4. Press Run and watch the console for `[HoloCube]` lines.

## Settings
- Sketch: `DISPLAY_OFFSET = 96` (from the calibration sketch), `MAX_FRAMES = 30` (lower it if the app fails to start).
- Python: `FLIP_TOP_BOTTOM`, `FLIP_LEFT_RIGHT`, `SAFE` (visible area inside the 25 mm cube), `CONTRAST`.
