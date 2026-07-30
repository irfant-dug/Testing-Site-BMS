# SPDX-FileCopyrightText: 2024 Wai Weng for Cytron Technologies
# SPDX-License-Identifier: MIT
"""
NTC thermistor readout + HTTP telemetry.
Cytron IRIV IO Controller (RP2350A, CircuitPython) with WIZnet W5500.

Failure policy: if anything goes wrong, blink, skip this reading, try again
next cycle. Never reboot. A missed sample is acceptable.

Sensor : 10 k NTC @ 25 C, B25/85 = 3435 K  (RS 124-1079 family)
Circuit: +5 V --- [NTC] ---+--- [R_FIXED 1k] --- GND
                           |
                         AN0/AN1
"""

import time
import math
import board
import busio
import digitalio
import analogio
import gc  

import adafruit_connection_manager
import adafruit_requests
from adafruit_wiznet5k.adafruit_wiznet5k import WIZNET5K

# ==========================================================================
# CONFIGURATION
# ==========================================================================

#ktelegraf IP
POST_URL = "http://172.18.244.84:8000/write"
HTTP_TIMEOUT_S = 8          # keep short; library default is ~60 s

# --- thermistor calibration: measure these on YOUR board ---
ADC_REF_MV = 3320.0         # measured 3V3 rail
AN_ATTENUATION = 16.0 / 5.0  # IRIV voltage-mode front end
EXCITATION_MV = 5000.0      # measured 5 V rail under load
R_BOTTOM_OHM = 971.4        # R_FIXED || Z_in(AN); 1000 || 34000 placeholder
NTC_ON_TOP = True           # True = NTC to +5 V, fixed resistor to GND

# Steinhart-Hart, fitted to the datasheet Rst column over -20..+80 C
SH_A = 8.898012e-04
SH_B = 2.509924e-04
SH_C = 1.953374e-07

OVERSAMPLE = 32

# ==========================================================================
# HARDWARE
# ==========================================================================

led = digitalio.DigitalInOut(board.GP29)
led.direction = digitalio.Direction.OUTPUT

spi_bus = busio.SPI(board.SCK, MOSI=board.MOSI, MISO=board.MISO)
cs = digitalio.DigitalInOut(board.W5500_CS)

an0 = analogio.AnalogIn(board.AN0)
an1 = analogio.AnalogIn(board.AN1)

CHANNELS = (("temperature1", an0), ("temperature2", an1))

session = None              # Initialize Ethernet session

def error_blink(seconds):
    #blink LED for x seconds
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        led.value = True
        time.sleep(0.25)
        led.value = False
        time.sleep(0.25)


# ==========================================================================
# SENSOR
# ==========================================================================


def read_voltage_mv(channel):
    total = 0
    for _ in range(OVERSAMPLE):
        total += channel.value
    return total / OVERSAMPLE * ADC_REF_MV / 65536 * AN_ATTENUATION


def voltage_to_ohms(v_mv):
    """None if the reading looks like an open or shorted sensor."""
    margin = EXCITATION_MV * 0.01
    if v_mv < margin or v_mv > (EXCITATION_MV - margin):
        return None
    if NTC_ON_TOP:
        return R_BOTTOM_OHM * (EXCITATION_MV - v_mv) / v_mv
    return R_BOTTOM_OHM * v_mv / (EXCITATION_MV - v_mv)


def ohms_to_celsius(r_ohm):
    if r_ohm is None or r_ohm <= 0.0:
        return None
    y = math.log(r_ohm)
    inv_t = SH_A + SH_B * y + SH_C * y * y * y
    if inv_t <= 0.0:
        return None
    return (1.0 / inv_t) - 273.15


def read_all():
    """Return {field: degC} for every healthy channel. Faults are omitted."""
    out = {}
    for name, channel in CHANNELS:
        mv = read_voltage_mv(channel)
        ohms = voltage_to_ohms(mv)
        degc = ohms_to_celsius(ohms)
        if degc is None:
            print("{}: {:7.1f} mV   sensor fault".format(name, mv))
        else:
            print("{}: {:7.1f} mV   {:8.1f} ohm   {:6.2f} C".format(
                name, mv, ohms, degc))
            out[name] = round(degc, 1)
    return out


# ==========================================================================
# NETWORK
# ==========================================================================


def connect():
    """Bring up the W5500 and build a Session. Raises on failure."""
    global session
    try:
        adafruit_connection_manager.connection_manager_close_all(
            release_references=True)
    except Exception as e:
        print("net: close_all:", e)
        pass                    # nothing to release on first run
    gc.collect()
    eth = WIZNET5K(spi_bus, cs)
    pool = adafruit_connection_manager.get_radio_socketpool(eth)
    ssl_context = adafruit_connection_manager.get_radio_ssl_context(eth)
    session = adafruit_requests.Session(pool, ssl_context)
    print("net: up,", eth.pretty_ip(eth.ip_address))


def post(payload):
    """POST the payload. Raises on failure."""
    resp = None
    try:
        resp = session.post(POST_URL, json=payload, timeout=HTTP_TIMEOUT_S)
        print("net:", resp.status_code, resp.text)
        if not 200 <= resp.status_code < 300:
            raise RuntimeError("HTTP %d" % resp.status_code)
    finally:
        if resp is not None:
            resp.close()        # MUST happen: the W5500 has only 8 sockets


# ==========================================================================
# MAIN
# ==========================================================================
#Put everything in try except catch to avoid MCU from stalling
while True:
    try:
        readings = read_all()
        if readings:
            if session is None:
                connect()
            post(readings)
        else:
            error_blink(5)
    except Exception as e:
        print("error:", e)
        session = None
        error_blink(5)
    finally:
        time.sleep(60)
