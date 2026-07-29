# SPDX-FileCopyrightText: 2024 Wai Weng for Cytron Technologies
# SPDX-License-Identifier: MIT
"""
NTC thermistor readout on the Cytron IRIV IO Controller (AN-IN in Voltage Mode).

Sensor : 10 k NTC @ 25 C, B25/85 = 3435 K  (RS 124-1079 family)
Circuit: +5 V --- [NTC] ---+--- [R_FIXED 1k] --- GND
                           |
                         AN0/AN1

The 1 k bottom leg is deliberately small so that the AN input's own
~34 k input impedance (which sits in PARALLEL with it) does not dominate.
That parallel combination is what R_BOTTOM_OHM below must represent.
"""

import time
import math
import board
import analogio

import busio
import digitalio
import adafruit_connection_manager
import adafruit_requests
from adafruit_wiznet5k.adafruit_wiznet5k import WIZNET5K

led = digitalio.
def led_on():
    led.value = True

## Ethernet 
print("Setting Up Network")

POST_URL = "http://172.18.244.84:8000/write"

cs = digitalio.DigitalInOut(board.W5500_CS)
spi_bus = busio.SPI(board.SCK, MOSI=board.MOSI, MISO=board.MISO)

# Initialize ethernet interface with DHCP
eth = WIZNET5K(spi_bus, cs)

# Initialize a requests session
pool = adafruit_connection_manager.get_radio_socketpool(eth)
ssl_context = adafruit_connection_manager.get_radio_ssl_context(eth)
requests = adafruit_requests.Session(pool, ssl_context)

print("Chip Version:", eth.chip)
print("MAC Address:", [hex(i) for i in eth.mac_address])
print("My IP address is:", eth.pretty_ip(eth.ip_address))


##

# --------------------------------------------------------------------------
# CALIBRATION CONSTANTS  -- measure these on YOUR board, do not trust nominal
# --------------------------------------------------------------------------

# ADC reference / 3V3 rail, in mV. Nominally ~3320.
ADC_REF_MV = 3320.0

# IRIV voltage-mode front-end attenuation (0-10 V range -> 0-3.3 V at the pin).
AN_ATTENUATION = 16.0 / 5.0

# Excitation rail feeding the top of the divider, in mV.
# Measure the actual 5 V rail with a DMM and put the real number here:
# a 2 % error here becomes roughly 0.6 C of error at 25 C.
EXCITATION_MV = 5000.0

# Effective bottom-leg resistance in ohms = R_FIXED || Z_in(AN).
# EASIEST WAY TO GET THIS: power the board off, leave the 1 k fitted,
# disconnect the thermistor, and measure resistance from the AN terminal
# to GND with a DMM. That reading IS this number.
# 1000 || 34000 = 971.4, which is the placeholder used here.
R_BOTTOM_OHM = 971.4

# Divider orientation. True  = NTC to +5 V, fixed resistor to GND (as drawn).
#                     False = fixed resistor to +5 V, NTC to GND.
NTC_ON_TOP = True

# Steinhart-Hart coefficients least-squares fitted to the datasheet nominal
# (Rst) column over -20 C .. +80 C. Max deviation from the table: 0.04 C.
# For reference, the plain beta equation with B = 3435 is off by 1.1 C at 0 C
# and 2.6 C at -20 C, which is why it is not used here.
SH_A = 8.898012e-04
SH_B = 2.509924e-04
SH_C = 1.953374e-07

# Number of ADC samples averaged per reading.
OVERSAMPLE = 32

# --------------------------------------------------------------------------

an0 = analogio.AnalogIn(board.AN0)
an1 = analogio.AnalogIn(board.AN1)


def read_voltage_mv(channel, samples=OVERSAMPLE):
    """Return the analog input terminal voltage in millivolts (Voltage Mode).

    channel : an analogio.AnalogIn object, e.g. an0 or an1
    samples : how many raw conversions to average (noise reduction)
    """
    total = 0
    for _ in range(samples):
        total += channel.value
    raw = total / samples
    return raw * ADC_REF_MV / 65536 * AN_ATTENUATION


def voltage_to_ohms(v_mv):
    """Convert a divider node voltage (mV) into thermistor resistance (ohms).

    Returns None if the reading looks like an open or shorted sensor.
    """
    # Reject the top and bottom 1 % of the excitation range as a fault.
    margin = EXCITATION_MV * 0.01
    if v_mv < margin or v_mv > (EXCITATION_MV - margin):
        return None

    if NTC_ON_TOP:
        # V = Vexc * Rb / (Rntc + Rb)   ->   Rntc = Rb * (Vexc - V) / V
        return R_BOTTOM_OHM * (EXCITATION_MV - v_mv) / v_mv
    else:
        # V = Vexc * Rntc / (Rtop + Rntc)  ->  Rntc = Rtop * V / (Vexc - V)
        return R_BOTTOM_OHM * v_mv / (EXCITATION_MV - v_mv)


def ohms_to_celsius(r_ohm):
    """Steinhart-Hart resistance -> temperature in degrees Celsius."""
    if r_ohm is None or r_ohm <= 0.0:
        return None
    y = math.log(r_ohm)
    inv_t = SH_A + SH_B * y + SH_C * y * y * y
    if inv_t <= 0.0:
        return None
    return (1.0 / inv_t) - 273.15


def read_temperature_c(channel):
    """Full chain: ADC -> mV -> ohms -> degrees C. None on sensor fault."""
    return ohms_to_celsius(voltage_to_ohms(read_voltage_mv(channel)))


def describe(name, channel):
    mv = read_voltage_mv(channel)
    r = voltage_to_ohms(mv)
    t = ohms_to_celsius(r)

    temperature = t
    if temperature is None:
        temperature = 0
        try:
            payload = {name: round(temperature, 1)}        

            # Send POST request with JSON body
            print("Posting to", POST_URL)
            r = requests.post(POST_URL, json=payload)
            print("-" * 40)
            print("Status:", r.status_code)
            print(r.text)
            print("-" * 40)
            r.close()
        except:
            print("Problem With data Transmission")


    if t is None:
        state = "OPEN" if mv < EXCITATION_MV / 2 else "SHORT"
        if not NTC_ON_TOP:
            state = "SHORT" if mv < EXCITATION_MV / 2 else "OPEN"
        return "{}: {:7.1f} mV   sensor fault ({})".format(name, mv, state)
    return "{}: {:7.1f} mV   {:8.1f} ohm   {:6.2f} C".format(name, mv, r, t)


while True:
    print(describe("temperature1", an0))
    print(describe("temperature2", an1))
    time.sleep(60.0)