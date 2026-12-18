# Land / sea map of the world, 180 x 90 cells (2 degrees each), from Natural Earth
# (ne_110m_land, public domain). Row 0 is 90 N, column 0 is 180 W. 1 bit per cell.
import base64, zlib

W, H = 180, 90
LAND = zlib.decompress(base64.b64decode(
    "eNq9lcFqFEEQhmvSkl5hZQIezCE4e/OiJEfBwO7BB/ANEvABzElEJNOaQ3yL+A4ectzBgHqRXL2l"
    "NUIuQkYDSYedTFtd1d3Tm92LINZhZ/bb2pqqv6p6AP6VZaUu2lk8tGg13mwC6EjvlVeIVda4L68C"
    "lU8ujh12vkuQVyGyGVfSWncrlLQ6+0y4+HJRC8b9G/gYjf5qHW41+1bY1vn2C/dwjJfhZ3t19Noa"
    "TMiAZatruux+Qw8oWxvwe7rsVY3QMLER33Sf5qDCGPKkwy621XfhBUAe8VDBS0xZFyNX1rGn52sA"
    "a+hvClQi2/nkMTh5XFJjDC0OxkybTJOqiFGlxdMQuqqCrIizmAeL5Qo+4WBsI8I53h3gtZzFmvD+"
    "oaNtxK6R8nIsCBs9hb/jI6hmFbBx+MMDwk3FWHLXxd5jwu3TKZxZWKUin/kWcwHSvqWWtcu+9QGz"
    "xfGiXlP6RyneqEaswekpy8O2qkZesfPUW6qK8YXFSL8j/rjMSk2sbLysPSzk5x32nrTCbKs4yY3v"
    "xiX2q1yIuAAOclVnVfEGumf6LijEO93u5O84wS2obmddcKdVQU3SSwkuTOjdoJdi3AV5SJLdX4EE"
    "qyDw+sN0MRHz/qxMBhGXbiJof6C/vZx407S5ahefr6rO2/2f8IIQP5KlVx5nOqsTHLxhUX0dxAQd"
    "LptrJ0dBSdiW3FZGAeeMm01SfzNg4TEtDdawFAarIR01ucRMGJc1j5HpRWwiLroBymgMSn0NC4+7"
    "ZBM8rGawU61QMziOC+S7XezkKO2LiOWUSAa8KrJO8Qi8KlKneA38gSqrFMfBkmpKfhH0nsYL13Fv"
    "6ud8/stBzsdCwX+3wXzsNRn6fQvVMn5kTclvkk5Y4cBZci6J1rVhGI9ewhv+bC47bHin3c9FR91s"
    "HvJ1K6HOm4+/X2cp1t2pmFoDdq7Vf4f/AB2O2EY="
))


def is_land(lat, lon):
    x = int((lon + 180) / 2) % W
    y = min(H - 1, max(0, int((90 - lat) / 2)))
    return (LAND[y * ((W + 7) // 8) + x // 8] >> (7 - x % 8)) & 1
