# SysMonitor

**A live terminal cockpit for CPU, memory, disk, network, temps, battery and users — built on `psutil`.**

## The idea

SysMonitor turns raw `psutil` readings into a branded, at-a-glance dashboard.
The `Sensor` class (`SysMonitor.py`) collects every metric and formats it as
colored tree output that is streamed to the console and written to log files by
a small file-logging engine (`server_logs.py`). The new `dashboard.py` launcher
wraps all of it in a polished `rich` Layout with usage bars, plus a
non-interactive `--demo`, single-snapshot, JSON export and live auto-refresh
modes.

```mermaid
flowchart TD
    P["psutil sampling<br/>CPU · mem · disk · net · temps · battery · uptime · users · OS"]
    P --> AGG["Metrics aggregation<br/>dashboard.collect() -> structured dict<br/>Sensor.Start_Sensor() -> colored text report"]
    AGG --> DASH["dashboard.py<br/>banner · menu loop · --demo / --live / --snapshot / --json"]
    DASH --> DISP["Dashboard display<br/>rich Layout / Table (plain-ANSI fallback)<br/>live · snapshot · temps"]
    DASH --> EXPORT["Report export<br/>JSON snapshot -> ./reports/*.json"]
    AGG --> LOGS["server_logs.Logs<br/>Core_Server_Logs/*.log"]
```

## Features

- Live `rich` dashboard: CPU (with core count + frequency + load average),
  memory, swap, disk, network I/O, temperatures, battery, uptime, logged-in
  users and OS info — with colored usage bars that go green → yellow → red.
- **Live mode** (`--live`) auto-refreshes every N seconds until `q` / Ctrl-C.
- **Single snapshot** (`--snapshot`) renders one frame and exits.
- **JSON export** (`--json`) prints a structured snapshot; the menu can also
  save timestamped snapshots to `./reports/`.
- **Demo mode** (`--demo`) runs the real features end-to-end (dashboard render +
  real `Sensor.Start_Sensor()` text report + JSON round-trip) and exits 0.
- Drives the **real `Sensor` class** from `SysMonitor.py`; the underlying
  `SysMonitor.py` CLI (continuous polling, `--no-color`, `--quiet`) still works.
- Graceful **plain-ANSI fallback** when `rich` is not installed.
- EOF / pipe safe: `python3 dashboard.py < /dev/null` renders one snapshot and
  exits promptly; Ctrl-C always exits 0.

## Hardware it reads

No extra hardware is needed. SysMonitor shows what the machine reports about itself, and leaves out what it does not have.

![Hardware parts and the psutil calls that read them](docs/hardware_map.png)

### Parts

<table>
  <tr>
    <td align="center" valign="top" width="33%"><img src="docs/components/cpu.jpg" width="250" alt="Desktop CPU (AMD Ryzen 7 3700X)"><br><b>CPU</b><br>Load, frequency, temperature</td>
    <td align="center" valign="top" width="33%"><img src="docs/components/ram.jpg" width="250" alt="DDR4 RAM module"><br><b>RAM</b><br>Memory and swap use</td>
    <td align="center" valign="top" width="33%"><img src="docs/components/ssd.jpg" width="250" alt="NVMe SSD, M.2 2280"><br><b>NVMe SSD</b><br>Space on one mount point</td>
  </tr>
</table>

The photos show the type of part, not this exact build. Credits: [docs/CREDITS.md](docs/CREDITS.md).

### Schematic

![Where the readings come from in a typical laptop](docs/schematic_sensors.svg)

## Quickstart

```bash
pip install -r requirements.txt
python3 dashboard.py           # interactive menu
python3 dashboard.py --demo    # scripted showcase, exits 0
```

Representative slice of the real `--demo` output (colors stripped):

```
────────────────────────────── SysMonitor — demo ───────────────────────────────
╭──────────────────────────────────────────────────────────────────────────────╮
│   SysMonitor    A live terminal cockpit for CPU, memory, disk, net, temps &    │
│ power.                                                                          │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─────────────── System ───────────────╮╭────────── Sensors & Users ───────────╮
│ CPU      │   1.9%   8c/16t @ 2900MHz  ││ Battery │  94.4%  on battery          │
│ Load avg │ 1.13 0.77 0.48             ││ acpitz  │ 20.0 °C                     │
│ Memory   │  38.5%   11.8/30.6 GB      ││ Users   │ user@seat0 (login screen)   │
│ Disk /   │  71.4%   320/468 GB        ││         │ user@:1 (:1)                │
│ Network  │ ↑ 5874.5 MB  ↓ 4107.4 MB   ││                                       │
╰──────────────────────────────────────╯╰──────────────────────────────────────╯
╭──────────────── Sensor.Start_Sensor() text report (first lines) ─────────────╮
│ [*] System Uptime: 7:36:56                                                    │
│ [*] CPU Usage: 1.7%                                                            │
│ [*] Component Temperatures:                                                    │
│     [1] Sensor: acpitz                                                         │
╰──────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────────── Demo summary ────────────────────────────────╮
│ CPU 1.9%  (8c/16t)                                                             │
│ Memory 38.5% of 30.6 GB                                                        │
│ Disk 71.4% on /                                                                │
│ Temps sampled: 7   Battery: 94.4                                               │
│ Uptime 7:36:56   Users 2                                                       │
│ JSON snapshot -> reports/snapshot_20260705_210139.json (1058 bytes, OK)       │
╰──────────────────────────────────────────────────────────────────────────────╯
Demo complete — all features exercised, exit 0.
```

## Screenshots

<!-- Drop dashboard captures into docs/screenshots/ and uncomment the slot below. -->
<!-- ![SysMonitor live dashboard](docs/screenshots/dashboard.png) -->

## Usage

Dashboard launcher (`dashboard.py`):

| Command | What it does |
| --- | --- |
| `python3 dashboard.py` | Interactive menu (live / snapshot / report / JSON / temps). |
| `python3 dashboard.py --demo` | Non-interactive showcase, exits 0. |
| `python3 dashboard.py --live [--interval 2]` | Auto-refresh until `q` / Ctrl-C. |
| `python3 dashboard.py --snapshot` | One frame and exit. |
| `python3 dashboard.py --json` | Structured JSON snapshot to stdout. |
| `python3 dashboard.py --disk-path /home` | Report disk usage for a mount point. |

Underlying CLI (`SysMonitor.py`) still works for continuous text monitoring:

```bash
python3 SysMonitor.py -c -i 2 -n 2      # two passes then exit
python3 SysMonitor.py --quiet --no-color # plain report, no streamed lines
```

Library API:

```python
from SysMonitor import Sensor
import dashboard

sensor = Sensor(no_color=True)
report = sensor.Start_Sensor(verbose=False)   # colored text report as a string
sensor.close()                                # release log file handlers

snap = dashboard.collect(disk_path="/")       # structured dict of every metric
print(snap["cpu"]["percent"], snap["memory"]["total_gb"])
```

## Testing

```bash
python3 -m pytest -q
```

Currently **25 passing** (`test_sysmonitor.py` covers the Sensor/Logs core;
`test_dashboard.py` covers collection, JSON round-trip, and subprocess checks
for `--demo` exit 0 and EOF/pipe safety).

## Project layout

```
SysMonitor/
├── dashboard.py         # canonical launcher: menu + --demo/--live/--snapshot/--json
├── SysMonitor.py        # Sensor class + original CLI (psutil metrics)
├── server_logs.py       # Logs: file-based logging engine
├── test_dashboard.py    # dashboard tests (incl. --demo & EOF subprocess checks)
├── test_sysmonitor.py   # core Sensor/Logs tests
├── requirements.txt     # psutil (required), rich (optional)
├── pyproject.toml       # packaging metadata + console entry point
├── LICENSE              # MIT
├── docs/                # hardware picture, schematic, part photos
├── docs/screenshots/    # dashboard captures for the README
├── reports/             # JSON snapshots written by the menu / demo (generated)
└── Core_Server_Logs/    # per-sensor log files (generated)
```

## Requirements / optional dependencies

- **Required:** `psutil` (runtime metrics).
- **Optional:** `rich` — enables the polished Layout/Table UI. Without it,
  `dashboard.py` automatically falls back to plain ANSI output.
- **Dev:** `pytest` for the test suite.
- Temperature / fan / battery / brightness readings are hardware- and
  OS-dependent and degrade gracefully to "not available".
