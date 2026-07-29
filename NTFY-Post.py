import board
import busio
import digitalio
import adafruit_connection_manager
import adafruit_requests
from adafruit_wiznet5k.adafruit_wiznet5k import WIZNET5K

print("Wiznet5k ntfy.sh POST Test")

NTFY_URL = "http://ntfy.sh/slurm_maint_state_change"

cs = digitalio.DigitalInOut(board.W5500_CS)
spi_bus = busio.SPI(board.SCK, MOSI=board.MOSI, MISO=board.MISO)

eth = WIZNET5K(spi_bus, cs)

pool = adafruit_connection_manager.get_radio_socketpool(eth)
ssl_context = adafruit_connection_manager.get_radio_ssl_context(eth)
requests = adafruit_requests.Session(pool, ssl_context)

print("My IP:", eth.pretty_ip(eth.ip_address))

print("Posting to", NTFY_URL)
try:
    r = requests.post(NTFY_URL, data="Hi")
    print("Status:", r.status_code)
    print(r.text)
    r.close()
except Exception as e:
    print("Failed:", e)

print("Done!")