# HoloCube stand: print notes

| Part | Size (mm) | Print orientation |
|---|---|---|
| base.stl | 175 × 95 × 40 | open side up, no supports |
| cover.stl | 169 × 92 × 74 | flat plate on the bed, no supports (pillar groove floor bridges 40 mm) |
| pillar_back.stl | 42.4 × 69.7 × 2.8 | flat, grip ridges up |

PLA/PETG, 0.2 mm layers, 3 walls, 20 % infill.

**Cover:** sliding lid. It slides in from the front along grooves in the left, right and back walls and stops at the back; its top sits flush with the base. Notch at the front edge = finger pull. If it's too tight/loose, change `SLIDE_CLR` (0.25 mm).

**Hardware:** 4 × M3 × 6 screws (UNO Q → standoffs, self-tapping into 2.6 mm holes; set `STANDOFF_HOLE_D = 4.0` for heat-set inserts).

**Assembly:** OLED module goes face up in the top groove, header toward the back; wires drop through the slot in the groove floor, down the hollow pillar and through the cover into the base. The back panel slides down from the top in side-wall rails; the notch in its top clears the header.

**Check before printing:** `USB_Y_ON_BOARD` (USB-C position along the UNO Q edge, default 38 mm) and `OLED_W/OLED_D` (39 × 43 mm). All sizes are in the PARAMETERS block of `holocube_stand.py`; re-run it with `pip install manifold3d trimesh numpy pillow` to regenerate the STLs and previews.
