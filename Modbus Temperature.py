
import board
import time
from umodbus.serial import Serial as ModbusRTUMaster

# RTU Host/Master setup
host = ModbusRTUMaster(
    tx_pin=board.TX,
    rx_pin=board.RX,
    # baudrate=9600,        # optional, default 9600
    # data_bits=8,          # optional, default 8
    # stop_bits=1,          # optional, default 1
    # parity=None,          # optional, default None
)

while True:
    try:
        data = host.read_holding_registers(slave_addr=1, starting_addr=1, register_qty=1, signed=False)
        value = data[0]
        temperature = value / 10.0
    
        data1 = host.read_holding_registers(slave_addr=1, starting_addr=0, register_qty=1, signed=False)
        value1 = data1[0]
        humidity = value1 / 10.0

        print(f'Temperature: {temperature:.1f} °C',f'Humidity: {humidity:.1f} %')
    except:
        print("No Data From Slave")
    time.sleep(0.5)