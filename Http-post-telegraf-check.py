# SPDX-FileCopyrightText: 2021 ladyada for Adafruit Industries
# SPDX-License-Identifier: MIT

import board
import busio
import digitalio
import adafruit_connection_manager
import adafruit_requests
from adafruit_wiznet5k.adafruit_wiznet5k import WIZNET5K
import time
from umodbus.serial import Serial as ModbusRTUMaster

print("Wiznet5k WebClient Post to ktelegraf1")

POST_URL = "http://172.18.244.84:8000/write"

# RTU Host/Master setup
host = ModbusRTUMaster(
    tx_pin=board.TX,
    rx_pin=board.RX,
    # baudrate=9600,        # optional, default 9600
    # data_bits=8,          # optional, default 8
    # stop_bits=1,          # optional, default 1
    # parity=None,          # optional, default None
)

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

while True:
    try:
        data = host.read_holding_registers(slave_addr=1, starting_addr=1, register_qty=1, signed=False)
        value = data[0]
        temperature1 = value / 10.0
    
        data1 = host.read_holding_registers(slave_addr=1, starting_addr=0, register_qty=1, signed=False)
        value1 = data1[0]
        humidity1 = value1 / 10.0

    except:
        print("No Data From Slave")
        
    try:
        payload = {"temperature1": round(temperature1, 1), "humidity1": round(humidity1, 1)}        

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
    time.sleep(60)


    