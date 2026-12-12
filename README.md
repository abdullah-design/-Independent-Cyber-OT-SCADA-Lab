# Independent Cyber-OT SCADA Lab

A hands-on OT/ICS security lab that simulates a real industrial control system — a PLC-controlled oil pumping station — and demonstrates, end to end, how an unauthenticated Modbus TCP network can be exploited to physically sabotage a process, flood its control surface, and probe the limits of what a protocol-level attacker can and cannot falsify.

Everything in this repo is working code: a virtual PLC with live process physics, a live SCADA/HMI dashboard, and a standalone attacker script that exploits the exact same network path the operator uses. The PLC and the process are simulated, but the attack traffic is real Modbus TCP, sent over a real TCP connection and captured in Wireshark.

## Why this exists

Modbus TCP is still the most widely deployed protocol in industrial control systems worldwide, largely because of legacy equipment and the (often-violated) assumption that OT networks are air-gapped from the internet. It was designed in 1979 for direct serial wiring, with physical access as the only real security boundary. When the industry moved it onto Ethernet in 1999, the message format came along unchanged — zero authentication, zero encryption. This lab reproduces that exact weakness in a safe, self-contained environment and measures its real physical consequences.

## Architecture

```
┌─────────────────┐        Modbus TCP (127.0.0.1:5020)       ┌──────────────────┐
│   hmi_gui.py     │ ───────────────────────────────────────▶ │                  │
│  (legitimate      │ ◀─────────────────────────────────────── │  plc_server.py   │
│   operator HMI)   │                                          │  (virtual PLC +  │
└─────────────────┘                                          │  process physics) │
                                                                │                  │
┌─────────────────┐        Modbus TCP (same port, no auth)    │                  │
│  attack_sim.py   │ ───────────────────────────────────────▶ │                  │
│  (attacker —      │ ◀─────────────────────────────────────── └──────────────────┘
│   no credentials) │
└─────────────────┘

                    Both clients are captured live in Wireshark
                           (filter: tcp.port == 5020)
```

`plc_server.py` is the only process that owns ground truth. It runs a background physics loop that reads the current Pump/Valve coil state every second and updates pressure, flow, and the high-pressure alarm accordingly — exactly like a real PLC scan cycle. `hmi_gui.py` and `attack_sim.py` are both just Modbus TCP clients talking to it; the protocol has no way to tell them apart.

### Modbus register map

| Point | Address | Table | Access | Meaning |
|---|---|---|---|---|
| Pressure | HR[0] | Holding Register | read/write | Pipeline pressure, PSI |
| Flow | HR[1] | Holding Register | read/write | Flow rate, bbl/min |
| Pump | CO[0] | Coil | read/write | Pump ON/OFF |
| Valve | CO[1] | Coil | read/write | Valve OPEN/CLOSED |
| High-pressure alarm | DI[0] | Discrete Input | **read-only** | Set automatically by the PLC when pressure > 250 PSI |

### Process physics (`plc_server.py`)

- Pump ON + Valve CLOSED → pressure rises (+6 PSI/tick), flow decays
- Pump ON + Valve OPEN → pressure falls (−10 PSI/tick), flow rises (+4 bbl/min/tick)
- Pump OFF → pressure and flow both decay toward 0, regardless of valve position
- Pressure crossing 250 PSI → the PLC itself sets the high-pressure alarm discrete input — no client ever writes to it directly

## Live demo — normal operation

| Operator HMI | SCADA dashboard |
|---|---|
| ![HMI normal](docs/images/hmi_normal.png) | ![Dashboard normal](docs/images/dashboard_normal_canvas.png) |

Pump and valve both running, pressure and tank level steady, alarm clear.

## The attack

`attack_sim.py` connects to the same PLC the operator uses, with no credentials — because standard Modbus TCP has no concept of authentication at all. It runs three scenarios, each testing a different security property:

### Scenario A — Unauthorized process sabotage
Forces `Pump=ON` and `Valve=CLOSED` every second, overriding whatever the operator is doing, driving pressure past the 250 PSI alarm threshold. This is the scenario with a visible, physical consequence.

```
[attacker] Connected to target PLC at 127.0.0.1:5020
[attacker] No credentials were required. No authentication exists in Modbus TCP.
SCENARIO A: Unauthorized Process Sabotage
Forcing Pump=ON and Valve=CLOSED every second for 45s, overriding the operator's own commands.
[attacker] [forcing pump ON, valve CLOSED] pressure=252 PSI  flow=0 bbl/min  alarm=True
```

| HMI during the attack | Dashboard during the attack | Attack running (code + live terminal + HMI) |
|---|---|---|
| ![HMI alarm](docs/images/hmi_alarm.png) | ![Dashboard alarm](docs/images/dashboard_alarm_canvas.png) | ![Attack running](docs/images/attack_running.png) |

### Scenario B — Rapid write flood
Sends 100 pump coil writes back to back with no delay, reaching 900–1200 writes/second. The PLC accepts every single one — there is no rate limiting on the control surface at all. In a real plant, this class of attack risks physically damaging equipment through rapid relay/motor cycling, independent of any single command's effect.

### Scenario C — Alarm spoofing attempt
Attempts to directly falsify the high-pressure alarm (Discrete Input[0]) so the operator would see "normal" during a real emergency. This attempt cannot even be constructed: Modbus TCP has no write function code for the Discrete Inputs table at all (function codes 5/15 write only to Coils). This is a genuine protocol-level boundary, not a security control — a useful, honest finding about exactly which points in a SCADA system are exposed and which are not.

## Traffic analysis (Wireshark)

Both the legitimate HMI and the attacker are plain TCP clients on the same port, so they are told apart by source port, not IP (both run on loopback in this lab). The capture confirms an ordinary, unauthenticated TCP handshake (SYN → SYN-ACK → ACK) followed directly by Modbus `Write Single Coil` requests — nothing about the handshake or the write requests requires any credential.

![Wireshark capture](docs/images/wireshark_capture.png)

## Findings & recommendations

| Finding | Recommendation |
|---|---|
| No authentication on any Modbus TCP write | Modbus/TCP Security (TLS + auth extension) or migrate to OPC UA, which has authentication built in |
| No rate limiting on coil/register writes | Network-based rate limiting / anomaly detection in front of the PLC |
| OT and attacker traffic indistinguishable at the protocol level | Network segmentation — OT traffic should never share a flat network with general IT/internet-facing hosts |
| No visibility into live Modbus commands | An ICS-aware IDS (e.g. Zeek/Suricata with a Modbus parser) watching for unexpected writes, rather than manual Wireshark review |
| Discrete Inputs cannot be spoofed directly | Not a vulnerability — but a reminder that writable points (Coils, Holding Registers) need the protection the read-only points get by protocol design |

## Tech stack

- **Python** — `pymodbus` for the Modbus TCP server and clients, `tkinter` for the operator HMI
- **Wireshark** — live packet capture and protocol analysis
- A separate SCADA dashboard was also built in **Ignition Perspective** (tag-driven animation, Gateway-level scripting, alarm-triggered audio) — see the screenshots above

## Scope and limitations

- The PLC is a Python process (`pymodbus`), not real PLC hardware, and the process physics are deliberately simplified.
- Everything runs on one machine over loopback, on port 5020 (standard Modbus is 502, which usually needs elevated privileges). The write rates in Scenario B were measured on loopback and would be lower over a real network.
- Only the Modbus TCP path is attacked. The lab does not model a firewall, DMZ or IDS; these appear only as recommendations above.
- The Ignition Perspective dashboard is shown in screenshots only; its project export is not included in this repo.

## Running it locally

Requires Python 3 and `pymodbus`.

```bash
pip install pymodbus

# Terminal 1 — start the virtual PLC (must be running first, and stay running)
python plc_server.py

# Terminal 2 — start the operator HMI
python hmi_gui.py

# Terminal 3 — run the attack (while the above two are running)
python attack_sim.py all          # all three scenarios
python attack_sim.py sabotage     # just the pressure-sabotage scenario
python attack_sim.py flood        # just the write-flood scenario
python attack_sim.py spoof        # just the alarm-spoof attempt
```

Capture the traffic at the same time with `tcpdump`/Wireshark on the loopback interface, filtering on `tcp.port == 5020`.

## License

MIT — see [LICENSE](LICENSE).
