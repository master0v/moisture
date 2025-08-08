
import time
from smbus2 import SMBus

ADDR = 0x6a           # MCP3424 address (DIP OFF/OFF)
CONFIG = 0x18         # ch1 (00), continuous (1), 16-bit (10), PGA=1 (00)
DIVIDER = 0.6         # 10k:15k -> 0.6. Use 1.0 if no divider.

bus = SMBus(1)
bus.write_byte(ADDR, CONFIG)
time.sleep(0.1)

def read_ch1_volts():
    # For 16-bit mode the ADC returns 3 bytes: MSB, LSB, config
    data = bus.read_i2c_block_data(ADDR, 0, 3)
    raw = (data[0] << 8) | data[1]
    # Signed conversion
    if raw & 0x8000:
        raw -= 1 << 16
    # LSB is 2.048V / 32768 at PGA=1 in 16-bit mode
    v_adc = (raw * 2.048) / 32768.0
    v_sensor = v_adc / DIVIDER
    return v_sensor, v_adc

while True:
    vsense, vadc = read_ch1_volts()
    print(f"Sensor ~{vsense:.3f} V (ADC {vadc:.3f} V)")
    time.sleep(0.5)
