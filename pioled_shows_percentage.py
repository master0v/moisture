#!/usr/bin/env python3
import time, busio, board, sys
from PIL import Image, ImageDraw, ImageFont
import adafruit_ssd1306
from adafruit_bus_device.i2c_device import I2CDevice
import RPi.GPIO as GPIO

# ── Settings ────────────────────────────────────────────────────────────────
MCP3424_ADDR = 0x6A
RES_BITS     = 16
PGA_GAIN     = 1

CH      = 0                # 0 → "channel 1" on the chip
V_FULL  = 0.980            # 100 %
V_EMPTY = 2.018            #   0 %
SPAN_INV = 100.0 / (V_EMPTY - V_FULL)

DEBUG = True               # set False to silence console spam

LED_PIN = 16
LOW_PCT = 6.0

# ── GPIO ─────────────────────────────────────────────────────────────────────
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)
GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.output(LED_PIN, GPIO.LOW)

# ── I²C / Devices ───────────────────────────────────────────────────────────
i2c  = busio.I2C(board.SCL, board.SDA)
disp = adafruit_ssd1306.SSD1306_I2C(128, 32, i2c)
disp.fill(0); disp.show()
adc  = I2CDevice(i2c, MCP3424_ADDR)

# ── MCP3424 helpers ─────────────────────────────────────────────────────────
_SR_BITS  = {12:0b00, 14:0b01, 16:0b10, 18:0b11}[RES_BITS]
_PGA_BITS = {1:0b00, 2:0b01, 4:0b10, 8:0b11}[PGA_GAIN]
_VREF     = 2.048
_LSB      = _VREF / (PGA_GAIN * (1 << (RES_BITS - 1)))

def start_conversion(ch):
    cfg = (1<<7) | ((ch & 0x03)<<5) | (_SR_BITS<<2) | _PGA_BITS
    with adc:
        adc.write(bytes([cfg]))

def read_when_ready(timeout=0.25):
    t0  = time.monotonic()
    buf = bytearray(4 if RES_BITS == 18 else 3)
    while True:
        with adc:
            adc.readinto(buf)
        if (buf[-1] & 0x80) == 0:          # RDY bit cleared → data ready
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

    return raw * _LSB                     # volts (signed)

# ── Display helpers ─────────────────────────────────────────────────────────
W, H = disp.width, disp.height
image = Image.new("1", (W, H))
draw  = ImageDraw.Draw(image)

try:
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
except OSError:
    font = ImageFont.load_default()

def render_pct(pct):
    draw.rectangle((0, 0, W, H), fill=0)

    text = f"{pct:>5.1f}%"
    # Pillow ≥10: use textbbox instead of textsize
    l, t, r, b = draw.textbbox((0, 0), text, font=font)
    tw, th = (r - l), (b - t)

    draw.text(((W - tw)//2, (H - th)//2), text, font=font, fill=255)
    disp.image(image); disp.show()

# ── Main loop ───────────────────────────────────────────────────────────────
start_conversion(CH)

try:
    while True:
        v = read_when_ready()
        if v is not None:
            pct = max(0.0, min(100.0, (V_EMPTY - v) * SPAN_INV))
            if DEBUG:
                print(f"[{time.strftime('%H:%M:%S')}]  V = {v:6.4f} V → {pct:5.1f} %", file=sys.stderr)
            render_pct(pct)
            GPIO.output(LED_PIN, GPIO.HIGH if pct < LOW_PCT else GPIO.LOW)

        start_conversion(CH)        # trigger next one-shot conversion
        time.sleep(1)            # modest display refresh rate 0.05
except KeyboardInterrupt:
    disp.fill(0); disp.show()
    GPIO.output(LED_PIN, GPIO.LOW)
    GPIO.cleanup()
    print("\nStopped by user.", file=sys.stderr)
