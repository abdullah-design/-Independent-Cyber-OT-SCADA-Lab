"""
Virtual PLC - Sprint 3
Simulates a small oil-field pumping station over Modbus TCP.

Modbus map:
  Holding Register [0] -> Pipeline Pressure (PSI), range ~0-300
  Holding Register [1] -> Flow Rate (barrels/min), range ~0-50
  Coil [0]             -> Pump (True = ON / False = OFF)
  Coil [1]             -> Safety Valve (True = OPEN / False = CLOSED)
  Discrete Input [0]   -> High-Pressure Alarm (True = ALARM)

Physics (simplified, for lab purposes):
  - Pump ON + Valve CLOSED  -> pressure rises, flow stays near 0
  - Valve OPEN              -> pressure falls, flow rises
  - Pump OFF + Valve CLOSED -> pressure and flow slowly decay toward 0
  - Pressure > HIGH_PRESSURE_LIMIT -> Discrete Input[0] alarm set automatically
"""

from pymodbus.server import StartTcpServer
from pymodbus.datastore import (
    ModbusSequentialDataBlock,
    ModbusServerContext,
    ModbusSlaveContext,
)
import logging
import threading
import time

logging.basicConfig()
log = logging.getLogger()
log.setLevel(logging.INFO)

HIGH_PRESSURE_LIMIT = 250          # PSI - alarm threshold
MAX_PRESSURE = 300                 # PSI - physical ceiling
MAX_FLOW = 50                      # barrels/min
PRESSURE_RISE_RATE = 6             # PSI per tick when valve closed + pump on
PRESSURE_FALL_RATE = 10            # PSI per tick when valve open
PRESSURE_DECAY_RATE = 2            # PSI per tick when pump off + valve closed
FLOW_RISE_RATE = 4                 # barrels/min per tick when valve open
FLOW_FALL_RATE = 3                 # barrels/min per tick when valve closed
TICK_SECONDS = 1.0

# Register / coil addresses, named for clarity
REG_PRESSURE = 0
REG_FLOW = 1
COIL_PUMP = 0
COIL_VALVE = 1
DI_HIGH_PRESSURE_ALARM = 0


def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def simulate_process(context):
    """
    Background loop: reads the current Pump/Valve coil state every tick,
    updates pressure and flow accordingly, and raises the alarm discrete
    input automatically when pressure crosses the high-pressure limit.

    Runs forever in a daemon thread alongside the Modbus TCP server.
    """
    slave_id = 0x00
    pressure = 50.0
    flow = 0.0

    while True:
        # --- read current actuator state written by the HMI (or an attacker) ---
        pump_on = context[slave_id].getValues(1, COIL_PUMP, count=1)[0]      # fc=1 -> coils
        valve_open = context[slave_id].getValues(1, COIL_VALVE, count=1)[0]

        # --- update physics ---
        # Flow only rises when the pump is actually pushing fluid through an
        # open valve. An open valve with no pump running has nothing driving
        # flow, so it decays just like the fully-idle case.
        if valve_open and pump_on:
            pressure -= PRESSURE_FALL_RATE
            flow += FLOW_RISE_RATE
        elif (not valve_open) and pump_on:
            pressure += PRESSURE_RISE_RATE
            flow -= FLOW_FALL_RATE
        else:
            pressure -= PRESSURE_DECAY_RATE
            flow -= FLOW_FALL_RATE

        pressure = clamp(pressure, 0, MAX_PRESSURE)
        flow = clamp(flow, 0, MAX_FLOW)

        alarm = pressure > HIGH_PRESSURE_LIMIT

        # --- write updated process values back into the datastore ---
        context[slave_id].setValues(3, REG_PRESSURE, [int(pressure)])        # fc=3 -> holding registers
        context[slave_id].setValues(3, REG_FLOW, [int(flow)])
        context[slave_id].setValues(2, DI_HIGH_PRESSURE_ALARM, [alarm])      # fc=2 -> discrete inputs

        if alarm:
            log.warning(f"HIGH PRESSURE ALARM: {pressure:.0f} PSI (limit {HIGH_PRESSURE_LIMIT})")

        time.sleep(TICK_SECONDS)


def run_plc_server():
    print("Starting Virtual PLC (Modbus TCP Server) on localhost:5020...")
    print("Simulated process: oil-field pumping station")
    print(f"  HR[0]=pressure  HR[1]=flow  CO[0]=pump  CO[1]=valve  DI[0]=high-pressure alarm")

    store = ModbusServerContext(
        slaves=ModbusSlaveContext(
            di=ModbusSequentialDataBlock(0, [0] * 100),     # discrete inputs (alarms)
            co=ModbusSequentialDataBlock(0, [0] * 100),     # coils (pump, valve)
            hr=ModbusSequentialDataBlock(0, [50, 0] + [0] * 98),  # holding regs (pressure, flow)
            ir=ModbusSequentialDataBlock(0, [0] * 100),
        ),
        single=True,
    )

    sim_thread = threading.Thread(target=simulate_process, args=(store,), daemon=True)
    sim_thread.start()

    StartTcpServer(context=store, address=("127.0.0.1", 5020))


if __name__ == "__main__":
    run_plc_server()
