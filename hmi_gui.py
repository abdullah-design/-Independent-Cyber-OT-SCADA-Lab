"""
SCADA HMI Dashboard - Sprint 3
Graphical operator interface for the oil-field pumping station simulated
by plc_server.py.

Modbus map (must match plc_server.py):
  Holding Register [0] -> Pipeline Pressure (PSI)
  Holding Register [1] -> Flow Rate (barrels/min)
  Coil [0]             -> Pump (True = ON / False = OFF)
  Coil [1]             -> Safety Valve (True = OPEN / False = CLOSED)
  Discrete Input [0]   -> High-Pressure Alarm (True = ALARM)
"""

import tkinter as tk
from tkinter import messagebox
from pymodbus.client import ModbusTcpClient
import threading
import time

HIGH_PRESSURE_LIMIT = 250  # must match plc_server.py, used only for the bar color


class SCADA_HMI_App:
    def __init__(self, root):
        self.root = root
        self.root.title("SCADA HMI Dashboard - Oil Pumping Station")
        self.root.geometry("560x620")
        self.root.config(bg="#1e1e1e")

        self.client = ModbusTcpClient("127.0.0.1", port=5020)
        self.is_connected = False
        self.running = True

        # local mirror of actuator state, so button clicks don't need a read first
        self.pump_on = False
        self.valve_open = False

        self.create_widgets()

        self.thread = threading.Thread(target=self.poll_plc, daemon=True)
        self.thread.start()

    def create_widgets(self):
        title_label = tk.Label(
            self.root, text="Oil Pumping Station - HMI", font=("Arial", 16, "bold"),
            fg="#ffffff", bg="#1e1e1e"
        )
        title_label.pack(pady=15)

        self.status_indicator = tk.Label(
            self.root, text="Status: Disconnected", font=("Arial", 11, "bold"),
            fg="#ff4d4d", bg="#1e1e1e"
        )
        self.status_indicator.pack(pady=5)

        # --- Pressure frame ---
        frame_pressure = tk.Frame(self.root, bg="#2d2d2d", bd=2, relief="groove")
        frame_pressure.pack(pady=10, padx=20, fill="x")

        tk.Label(
            frame_pressure, text="Pipeline Pressure (PSI)", font=("Arial", 11),
            fg="#b0b0b0", bg="#2d2d2d"
        ).pack(pady=(8, 2))

        self.pressure_value_label = tk.Label(
            frame_pressure, text="---", font=("Arial", 28, "bold"),
            fg="#4da6ff", bg="#2d2d2d"
        )
        self.pressure_value_label.pack()

        self.pressure_canvas = tk.Canvas(
            frame_pressure, width=460, height=24, bg="#1e1e1e",
            highlightthickness=0
        )
        self.pressure_canvas.pack(pady=(4, 10))
        self.pressure_bar = self.pressure_canvas.create_rectangle(
            0, 0, 0, 24, fill="#4da6ff", width=0
        )

        # --- Flow frame ---
        frame_flow = tk.Frame(self.root, bg="#2d2d2d", bd=2, relief="groove")
        frame_flow.pack(pady=10, padx=20, fill="x")

        tk.Label(
            frame_flow, text="Flow Rate (barrels/min)", font=("Arial", 11),
            fg="#b0b0b0", bg="#2d2d2d"
        ).pack(pady=(8, 2))

        self.flow_value_label = tk.Label(
            frame_flow, text="---", font=("Arial", 20, "bold"),
            fg="#5cb85c", bg="#2d2d2d"
        )
        self.flow_value_label.pack(pady=(0, 10))

        # --- Alarm indicator ---
        self.alarm_label = tk.Label(
            self.root, text="NORMAL", font=("Arial", 13, "bold"),
            fg="#5cb85c", bg="#1e1e1e"
        )
        self.alarm_label.pack(pady=10)

        # --- Control frame (Pump / Valve) ---
        frame_control = tk.Frame(self.root, bg="#2d2d2d", bd=2, relief="groove")
        frame_control.pack(pady=10, padx=20, fill="x")

        tk.Label(
            frame_control, text="Controls", font=("Arial", 11, "bold"),
            fg="#b0b0b0", bg="#2d2d2d"
        ).pack(pady=(8, 5))

        self.btn_pump = tk.Button(
            frame_control, text="Pump: OFF", command=self.toggle_pump,
            font=("Arial", 11, "bold"), bg="#5a5a5a", fg="white", width=20
        )
        self.btn_pump.pack(pady=5)

        self.btn_valve = tk.Button(
            frame_control, text="Valve: CLOSED", command=self.toggle_valve,
            font=("Arial", 11, "bold"), bg="#5a5a5a", fg="white", width=20
        )
        self.btn_valve.pack(pady=(5, 10))

        # --- Exit button ---
        btn_quit = tk.Button(
            self.root, text="Exit HMI", command=self.on_closing,
            font=("Arial", 10, "bold"), bg="#d9534f", fg="white", width=15
        )
        btn_quit.pack(pady=15)

    # ------------------------------------------------------------------
    # Polling loop: reads pressure, flow and alarm every 1.5s and updates
    # the display. Runs on a background thread so the GUI never freezes.
    # ------------------------------------------------------------------
    def poll_plc(self):
        if self.client.connect():
            self.is_connected = True
            self.status_indicator.config(text="Status: Connected to PLC", fg="#5cb85c")
        else:
            self.status_indicator.config(text="Status: Connection Failed", fg="#ff4d4d")
            return

        while self.running:
            try:
                hr = self.client.read_holding_registers(address=0, count=2)
                di = self.client.read_discrete_inputs(address=0, count=1)

                if not hr.isError() and not di.isError():
                    pressure = hr.registers[0]
                    flow = hr.registers[1]
                    alarm = di.bits[0]

                    self.pressure_value_label.config(text=f"{pressure} PSI")
                    self.flow_value_label.config(text=f"{flow} bbl/min")

                    # update pressure bar width + color
                    bar_width = int((pressure / 300) * 460)
                    bar_color = "#4da6ff" if pressure < HIGH_PRESSURE_LIMIT else "#ff4d4d"
                    self.pressure_canvas.coords(self.pressure_bar, 0, 0, bar_width, 24)
                    self.pressure_canvas.itemconfig(self.pressure_bar, fill=bar_color)

                    if alarm:
                        self.alarm_label.config(text="⚠ HIGH PRESSURE ALARM ⚠", fg="#ff4d4d")
                    else:
                        self.alarm_label.config(text="NORMAL", fg="#5cb85c")
                else:
                    self.status_indicator.config(text="Status: Read Error", fg="#ff4d4d")
            except Exception:
                self.status_indicator.config(text="Status: Connection Lost", fg="#ff4d4d")

            time.sleep(1.5)

    # ------------------------------------------------------------------
    # Operator controls
    # ------------------------------------------------------------------
    def toggle_pump(self):
        if not self.is_connected:
            messagebox.showerror("Error", "Not connected to PLC!")
            return
        try:
            self.pump_on = not self.pump_on
            result = self.client.write_coil(address=0, value=self.pump_on)
            if not result.isError():
                self.btn_pump.config(
                    text=f"Pump: {'ON' if self.pump_on else 'OFF'}",
                    bg="#5cb85c" if self.pump_on else "#5a5a5a",
                )
            else:
                messagebox.showerror("Error", "Failed to write Pump coil.")
                self.pump_on = not self.pump_on  # revert local state
        except Exception as e:
            messagebox.showerror("Error", f"Write failed: {e}")

    def toggle_valve(self):
        if not self.is_connected:
            messagebox.showerror("Error", "Not connected to PLC!")
            return
        try:
            self.valve_open = not self.valve_open
            result = self.client.write_coil(address=1, value=self.valve_open)
            if not result.isError():
                self.btn_valve.config(
                    text=f"Valve: {'OPEN' if self.valve_open else 'CLOSED'}",
                    bg="#5cb85c" if self.valve_open else "#5a5a5a",
                )
            else:
                messagebox.showerror("Error", "Failed to write Valve coil.")
                self.valve_open = not self.valve_open  # revert local state
        except Exception as e:
            messagebox.showerror("Error", f"Write failed: {e}")

    def on_closing(self):
        self.running = False
        try:
            self.client.close()
        except Exception:
            pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = SCADA_HMI_App(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()
