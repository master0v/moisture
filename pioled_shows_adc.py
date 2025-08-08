#!/usr/bin/env python3
import time
import busio
import board
from PIL import Image, ImageDraw, ImageFont
import adafruit_ssd1306
from adafruit_bus_device.i2c_device import I2CDevice

# ===== Settings =====
MCP3424_ADDR = 0x6A   # your ADC
RES_BITS     = 16     # {12,14,16,18}
PGA_GAIN     = 1      # {1,2,4,8}

# ===== Init I2C / devices =====
i2c  = busio.I2C(board.SCL, board.SDA)
disp = adafruit_ssd1306.SSD1306_I2C(128, 32, i2c)  # OLED at 0x3C
disp.fill(0); disp.show()
adc  = I2CDevice(i2c, MCP3424_ADDR)

# ===== MCP3424 helpers =====
_SR_BITS  = {12:0b00, 14:0b01, 16:0b10, 18:0b11}[RES_BITS]
_PGA_BITS = {1:0b00, 2:0b01, 4:0b10, 8:0b11}[PGA_GAIN]
_VREF     = 2.048
_LSB      = _VREF / (PGA_GAIN * (1 << (RES_BITS - 1)))

def start_conversion(ch):
    # RDY=1 (start), MODE=0 (one-shot), CH, S1:S0 (res), PGA
    cfg = (1<<7) | ((ch & 0x03)<<5) | (0<<4) | (_SR_BITS<<2) | _PGA_BITS
    with adc:
        adc.write(bytes([cfg]))

def read_when_ready(timeout=0.25):
    # RDY bit reads 0 when data is ready
    t0 = time.monotonic()
    buf = bytearray(4 if RES_BITS == 18 else 3)
    while True:
        with adc:
            adc.readinto(buf)
        if (buf[-1] & 0x80) == 0:  # RDY == 0 -> ready
            break
        if time.monotonic() - t0 > timeout:
            return None
        time.sleep(0.002)

    if RES_BITS == 18:
        raw = (buf[0]<<16) | (buf[1]<<8) | buf[2]
        if raw & (1<<17):
            raw -= (1<<18)
    else:
        raw = (buf[0]<<8) | buf[1]
        if RES_BITS == 12:
            raw >>= 4
        elif RES_BITS == 14:
            raw >>= 2
        sign_bit = 1 << (RES_BITS - 1)
        if raw & sign_bit:
            raw -= (1 << RES_BITS)

    return raw * _LSB

# ===== Display (2×2 grid) =====
width, height = disp.width, disp.height
image = Image.new("1", (width, height))
draw  = ImageDraw.Draw(image)
font  = ImageFont.load_default()

# Cell positions (x,y): 2 columns × 2 rows
cells = [(0, 0), (64, 0), (0, 16), (64, 16)]

def render_grid(values):
    draw.rectangle((0, 0, width, height), fill=0)
    for i, (x, y) in enumerate(cells):
        v = values[i]
        txt = f"{i+1}: ----" if v is None else f"{i+1}: {v:+.3f}V"
        draw.text((x, y), txt, font=font, fill=255)
    disp.image(image); disp.show()

# ===== Main loop (no scrolling/highlights) =====
values = [None, None, None, None]
ch = 0
start_conversion(ch)

while True:
    v = read_when_ready()
    if v is not None:
        values[ch] = v
    # kick off next channel immediately
    ch = (ch + 1) % 4
    start_conversion(ch)
    # draw the full 2×2 grid (static layout)
    render_grid(values)
    time.sleep(0.01)
