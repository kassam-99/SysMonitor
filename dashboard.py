#!/usr/bin/env python3
"""SysMonitor Dashboard — a live, branded terminal cockpit for your machine.

Canonical launcher for the SysMonitor project. Drives the real ``Sensor`` class
from ``SysMonitor.py`` plus ``psutil`` to render CPU, memory, disk, network I/O,
temperatures, battery, uptime, logged-in users and OS info.

Modes (argparse):
    (no args)   interactive menu loop (EOF / pipe safe -> exits cleanly)
    --demo      render ONE snapshot, print a summary, exit 0 (non-interactive)
    --snapshot  render a single live-style snapshot and exit
    --live      refresh every N seconds until 'q' / Ctrl-C
    --json      print a structured JSON snapshot and exit
    --interval  seconds between refreshes in --live (default 2.0)

Robustness: non-TTY / EOF / piped stdin never blocks; Ctrl-C exits 0.
"""
import argparse
import datetime
import io
import json
import os
import platform
import sys
import time

import psutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from SysMonitor import Sensor, strip_ansi  # noqa: E402

# --------------------------------------------------------------------------- #
# Optional rich (lazy, guarded) with a clean plain-ANSI fallback
# --------------------------------------------------------------------------- #
try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.layout import Layout
    from rich.live import Live
    from rich.text import Text
    from rich.align import Align
    from rich.prompt import Prompt
    _RICH = True
    _console = Console()
except Exception:  # pragma: no cover - only when rich missing
    _RICH = False
    _console = None

APP_NAME = "SysMonitor"
TAGLINE = "A live terminal cockpit for CPU, memory, disk, net, temps & power."

# Plain-ANSI palette used when rich is unavailable.
_C = {
    "cyan": "\033[36m", "magenta": "\033[35m", "green": "\033[32m",
    "red": "\033[31m", "yellow": "\033[33m", "bold": "\033[1m",
    "dim": "\033[2m", "reset": "\033[0m",
}


def _p(msg=""):
    print(msg)


def _bar(pct, width=20):
    """Return a text usage bar like [#####-----]."""
    pct = max(0.0, min(100.0, float(pct)))
    filled = int(round(pct / 100.0 * width))
    return "#" * filled + "-" * (width - filled)


def _sev(pct):
    """Map a percentage to a rich color / severity."""
    if pct >= 90:
        return "red"
    if pct >= 70:
        return "yellow"
    return "green"


# --------------------------------------------------------------------------- #
# Structured data collection (psutil directly, for clean numeric values)
# --------------------------------------------------------------------------- #
def collect(disk_path="/", cpu_interval=0.0):
    """Gather a structured snapshot of the system as a plain dict."""
    snap = {"timestamp": datetime.datetime.now().isoformat(timespec="seconds")}

    # CPU
    snap["cpu"] = {
        "percent": psutil.cpu_percent(interval=cpu_interval),
        "count_logical": psutil.cpu_count(logical=True),
        "count_physical": psutil.cpu_count(logical=False),
    }
    try:
        freq = psutil.cpu_freq()
        snap["cpu"]["freq_mhz"] = round(freq.current, 1) if freq else None
    except Exception:
        snap["cpu"]["freq_mhz"] = None
    try:
        snap["cpu"]["loadavg"] = [round(x, 2) for x in psutil.getloadavg()]
    except Exception:
        snap["cpu"]["loadavg"] = None

    # Memory
    vm = psutil.virtual_memory()
    snap["memory"] = {
        "total_gb": round(vm.total / 1024 ** 3, 2),
        "used_gb": round(vm.used / 1024 ** 3, 2),
        "available_gb": round(vm.available / 1024 ** 3, 2),
        "percent": vm.percent,
    }
    try:
        sw = psutil.swap_memory()
        snap["memory"]["swap_percent"] = sw.percent
    except Exception:
        snap["memory"]["swap_percent"] = None

    # Disk
    try:
        du = psutil.disk_usage(disk_path)
        snap["disk"] = {
            "path": disk_path,
            "total_gb": round(du.total / 1024 ** 3, 2),
            "used_gb": round(du.used / 1024 ** 3, 2),
            "free_gb": round(du.free / 1024 ** 3, 2),
            "percent": du.percent,
        }
    except Exception as e:
        snap["disk"] = {"path": disk_path, "error": str(e)}

    # Network
    try:
        net = psutil.net_io_counters()
        snap["network"] = {
            "sent_mb": round(net.bytes_sent / 1024 ** 2, 2),
            "recv_mb": round(net.bytes_recv / 1024 ** 2, 2),
            "packets_sent": net.packets_sent,
            "packets_recv": net.packets_recv,
        }
    except Exception as e:
        snap["network"] = {"error": str(e)}

    # Temperatures
    temps = {}
    try:
        for name, readings in (psutil.sensors_temperatures() or {}).items():
            for r in readings:
                key = f"{name}:{r.label}" if r.label else name
                temps[key] = round(r.current, 1)
    except Exception:
        pass
    snap["temperatures"] = temps

    # Battery
    snap["battery"] = None
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            snap["battery"] = {
                "percent": round(bat.percent, 1),
                "plugged": bool(bat.power_plugged),
            }
    except Exception:
        pass

    # Uptime
    try:
        boot = psutil.boot_time()
        up = int(time.time() - boot)
        snap["uptime"] = {
            "seconds": up,
            "human": str(datetime.timedelta(seconds=up)),
            "boot_time": datetime.datetime.fromtimestamp(boot).isoformat(timespec="seconds"),
        }
    except Exception:
        snap["uptime"] = None

    # Users
    users = []
    try:
        for u in psutil.users():
            users.append({
                "name": u.name,
                "terminal": u.terminal or "N/A",
                "host": (u.host if (u.host or "").strip() else "Local"),
                "since": datetime.datetime.fromtimestamp(u.started).strftime("%Y-%m-%d %H:%M"),
            })
    except Exception:
        pass
    snap["users"] = users

    # OS
    snap["os"] = {
        "system": platform.system(),
        "node": platform.node(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
    }
    return snap


# --------------------------------------------------------------------------- #
# Rich rendering
# --------------------------------------------------------------------------- #
def _banner_panel(snap):
    title = Text()
    title.append(f"  {APP_NAME}  ", style="bold white on blue")
    title.append(f"  {TAGLINE}", style="italic cyan")
    os_ = snap["os"]
    up = snap.get("uptime") or {}
    sub = Text(
        f"{os_['node']} · {os_['system']} {os_['release']} · "
        f"{os_['machine']} · up {up.get('human', '?')} · {snap['timestamp']}",
        style="dim",
    )
    return Panel(Align.center(Text.assemble(title, "\n", sub)),
                 border_style="blue", padding=(0, 1))


def _metric_bar(pct, label_extra=""):
    color = _sev(pct)
    t = Text()
    t.append(f"{pct:5.1f}% ", style=f"bold {color}")
    t.append(_bar(pct, 18), style=color)
    if label_extra:
        t.append(f"  {label_extra}", style="dim")
    return t


def _core_table(snap):
    tbl = Table(show_header=True, header_style="bold magenta", expand=True,
                border_style="bright_black")
    tbl.add_column("Metric", style="cyan", no_wrap=True)
    tbl.add_column("Value")

    cpu = snap["cpu"]
    extra = f"{cpu['count_physical'] or '?'}c/{cpu['count_logical']}t"
    if cpu.get("freq_mhz"):
        extra += f" @ {cpu['freq_mhz']:.0f}MHz"
    tbl.add_row("CPU", _metric_bar(cpu["percent"], extra))
    if cpu.get("loadavg"):
        tbl.add_row("Load avg", Text(" ".join(f"{x:.2f}" for x in cpu["loadavg"]), style="green"))

    mem = snap["memory"]
    tbl.add_row("Memory", _metric_bar(mem["percent"],
                f"{mem['used_gb']:.1f}/{mem['total_gb']:.1f} GB"))
    if mem.get("swap_percent") is not None:
        tbl.add_row("Swap", _metric_bar(mem["swap_percent"]))

    disk = snap["disk"]
    if "error" not in disk:
        tbl.add_row(f"Disk {disk['path']}", _metric_bar(disk["percent"],
                    f"{disk['used_gb']:.0f}/{disk['total_gb']:.0f} GB free {disk['free_gb']:.0f}"))
    else:
        tbl.add_row("Disk", Text(disk["error"], style="red"))

    net = snap["network"]
    if "error" not in net:
        tbl.add_row("Network", Text(
            f"↑ {net['sent_mb']:.1f} MB  ↓ {net['recv_mb']:.1f} MB   "
            f"pkts ↑{net['packets_sent']} ↓{net['packets_recv']}", style="green"))
    return tbl


def _side_table(snap):
    tbl = Table(show_header=True, header_style="bold magenta", expand=True,
                border_style="bright_black")
    tbl.add_column("Sensor", style="cyan", no_wrap=True)
    tbl.add_column("Reading")

    bat = snap["battery"]
    if bat:
        state = "plugged" if bat["plugged"] else "on battery"
        tbl.add_row("Battery", _metric_bar(bat["percent"], state))
    else:
        tbl.add_row("Battery", Text("no battery", style="dim"))

    temps = snap["temperatures"]
    if temps:
        for i, (name, val) in enumerate(list(temps.items())[:6]):
            col = "red" if val >= 80 else ("yellow" if val >= 60 else "green")
            tbl.add_row(name if i == 0 else "", Text(f"{val:.1f} °C", style=col))
    else:
        tbl.add_row("Temps", Text("not available", style="dim"))

    if snap["users"]:
        for i, u in enumerate(snap["users"][:4]):
            tbl.add_row("Users" if i == 0 else "",
                        Text(f"{u['name']}@{u['terminal']} ({u['host']})", style="green"))
    else:
        tbl.add_row("Users", Text("none", style="dim"))
    return tbl


def render_snapshot(snap):
    """Return a rich renderable (Layout) for a single snapshot."""
    layout = Layout()
    layout.split_column(
        Layout(_banner_panel(snap), name="head", size=4),
        Layout(name="body"),
        Layout(Panel(Text("Live monitor · press 'q' or Ctrl-C to quit · "
                           "python3 dashboard.py --help for all modes",
                           style="dim", justify="center"),
                     border_style="bright_black"), name="foot", size=3),
    )
    layout["body"].split_row(
        Layout(Panel(_core_table(snap), title="[bold]System[/]",
                     border_style="blue"), name="left"),
        Layout(Panel(_side_table(snap), title="[bold]Sensors & Users[/]",
                     border_style="magenta"), name="right"),
    )
    return layout


# --------------------------------------------------------------------------- #
# Plain-ANSI fallback rendering
# --------------------------------------------------------------------------- #
def render_snapshot_plain(snap, stream=None):
    stream = stream or sys.stdout
    C = _C

    def w(line=""):
        stream.write(line + "\n")

    os_ = snap["os"]
    up = snap.get("uptime") or {}
    w(f"{C['bold']}{C['cyan']}=== {APP_NAME} ==={C['reset']}  {TAGLINE}")
    w(f"{C['dim']}{os_['node']} · {os_['system']} {os_['release']} · "
      f"up {up.get('human','?')} · {snap['timestamp']}{C['reset']}")
    w()

    def bar_line(label, pct, extra=""):
        col = C[{"red": "red", "yellow": "yellow", "green": "green"}[_sev(pct)]]
        w(f"  {label:<14} {col}{pct:5.1f}%{C['reset']} [{_bar(pct)}] {C['dim']}{extra}{C['reset']}")

    cpu = snap["cpu"]
    bar_line("CPU", cpu["percent"],
             f"{cpu['count_physical'] or '?'}c/{cpu['count_logical']}t")
    if cpu.get("loadavg"):
        w(f"  {'Load avg':<14} {' '.join(f'{x:.2f}' for x in cpu['loadavg'])}")
    mem = snap["memory"]
    bar_line("Memory", mem["percent"], f"{mem['used_gb']:.1f}/{mem['total_gb']:.1f} GB")
    disk = snap["disk"]
    if "error" not in disk:
        bar_line(f"Disk {disk['path']}", disk["percent"],
                 f"{disk['used_gb']:.0f}/{disk['total_gb']:.0f} GB")
    net = snap["network"]
    if "error" not in net:
        w(f"  {'Network':<14} up {net['sent_mb']:.1f} MB  down {net['recv_mb']:.1f} MB")
    bat = snap["battery"]
    if bat:
        bar_line("Battery", bat["percent"], "plugged" if bat["plugged"] else "on battery")
    temps = snap["temperatures"]
    if temps:
        shown = ", ".join(f"{k} {v:.0f}C" for k, v in list(temps.items())[:4])
        w(f"  {'Temps':<14} {shown}")
    if snap["users"]:
        u = snap["users"][0]
        w(f"  {'Users':<14} {u['name']}@{u['terminal']} ({u['host']})"
          + (f" +{len(snap['users'])-1} more" if len(snap["users"]) > 1 else ""))
    w()


def print_snapshot(snap):
    """Print a single snapshot with rich if available, else plain ANSI."""
    if _RICH:
        _console.print(render_snapshot(snap))
    else:
        render_snapshot_plain(snap)


# --------------------------------------------------------------------------- #
# Live mode
# --------------------------------------------------------------------------- #
def run_live(interval=2.0, disk_path="/", max_frames=None):
    """Refresh the dashboard every `interval` seconds until 'q' / Ctrl-C.

    Falls back to a scroll-and-clear plain renderer without rich. Never blocks
    on a non-TTY stdin.
    """
    frames = 0
    try:
        if _RICH:
            with Live(render_snapshot(collect(disk_path)), console=_console,
                      screen=True, refresh_per_second=4, transient=True) as live:
                while True:
                    time.sleep(max(0.2, interval))
                    live.update(render_snapshot(collect(disk_path, cpu_interval=0.0)))
                    frames += 1
                    if max_frames is not None and frames >= max_frames:
                        break
                    if _key_quit_pressed():
                        break
        else:  # pragma: no cover - environment without rich
            while True:
                os.system("cls" if os.name == "nt" else "clear")
                render_snapshot_plain(collect(disk_path))
                time.sleep(max(0.2, interval))
                frames += 1
                if max_frames is not None and frames >= max_frames:
                    break
    except KeyboardInterrupt:
        pass
    if _RICH:
        _console.print("[green]Live monitor stopped.[/]")
    else:
        _p("Live monitor stopped.")


def _key_quit_pressed():
    """Non-blocking check for a 'q' keypress on POSIX TTYs; safe elsewhere."""
    if not sys.stdin.isatty():
        return False
    try:  # pragma: no cover - interactive only
        import select
        import termios
        import tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            r, _, _ = select.select([sys.stdin], [], [], 0)
            if r:
                return sys.stdin.read(1).lower() == "q"
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    except Exception:
        return False
    return False


# --------------------------------------------------------------------------- #
# Sensor text report (honors the SysMonitor.Sensor API directly)
# --------------------------------------------------------------------------- #
def sensor_text_report(disk_path="/", no_color=True):
    """Run the real Sensor.Start_Sensor once and return its formatted report."""
    sensor = Sensor(no_color=no_color)
    try:
        return sensor.Start_Sensor(continuous_monitoring=False, verbose=False,
                                   disk_path=disk_path)
    finally:
        sensor.close()


# --------------------------------------------------------------------------- #
# Interactive menu
# --------------------------------------------------------------------------- #
MENU = [
    ("Live dashboard (auto-refresh)", "live"),
    ("Single snapshot", "snapshot"),
    ("Raw Sensor text report", "report"),
    ("JSON snapshot -> ./reports", "json"),
    ("Temperatures & battery only", "temps"),
    ("Quit", "quit"),
]


def _print_menu(status=None):
    if _RICH:
        _console.print(_banner_panel(collect()))
        if status:
            _console.print(status)
        tbl = Table(show_header=False, box=None, padding=(0, 2))
        tbl.add_column(justify="right", style="bold yellow")
        tbl.add_column(style="white")
        for i, (label, _) in enumerate(MENU, 1):
            tbl.add_row(str(i), label)
        _console.print(Panel(tbl, title="[bold cyan]Menu[/]", border_style="cyan"))
    else:
        _p(f"{_C['bold']}{_C['cyan']}=== {APP_NAME} ==={_C['reset']} {TAGLINE}")
        if status:
            _p(status)
        for i, (label, _) in enumerate(MENU, 1):
            _p(f"  {_C['yellow']}{i}{_C['reset']}. {label}")


def _prompt(msg):
    """EOF/pipe-safe prompt. Returns None on EOF or non-TTY."""
    if not sys.stdin.isatty():
        return None
    try:
        if _RICH:
            return Prompt.ask(msg)
        return input(msg + " ")
    except (EOFError, KeyboardInterrupt):
        return None


def interactive_menu():
    if not sys.stdin.isatty():
        # Non-interactive stdin: show one snapshot and exit cleanly (no loop).
        _p("[non-interactive stdin detected — rendering one snapshot and exiting]")
        print_snapshot(collect(cpu_interval=0.0))
        return 0

    status = None
    while True:
        _print_menu(status)
        choice = _prompt("Select an option [1-6]")
        if choice is None:
            _p("\nGoodbye.")
            return 0
        choice = choice.strip().lower()
        action = None
        if choice.isdigit() and 1 <= int(choice) <= len(MENU):
            action = MENU[int(choice) - 1][1]
        elif choice in {"q", "quit", "exit"}:
            action = "quit"

        if action == "quit":
            _p("Goodbye.")
            return 0
        elif action == "live":
            secs = _prompt("Refresh interval seconds [2]") or "2"
            try:
                iv = float(secs)
            except ValueError:
                iv = 2.0
            run_live(interval=iv)
            status = "[green]Live session ended.[/]" if _RICH else "Live session ended."
        elif action == "snapshot":
            print_snapshot(collect(cpu_interval=0.3))
            status = None
        elif action == "report":
            report = sensor_text_report()
            _p(report)
            status = None
        elif action == "json":
            path = write_json_report(collect(cpu_interval=0.3))
            status = f"[green]Wrote {path}[/]" if _RICH else f"Wrote {path}"
        elif action == "temps":
            snap = collect()
            if _RICH:
                _console.print(Panel(_side_table(snap),
                               title="Sensors & Users", border_style="magenta"))
            else:
                render_snapshot_plain(snap)
            status = None
        else:
            status = "[red]Invalid choice, try 1-6.[/]" if _RICH else "Invalid choice."


def write_json_report(snap, out_dir=None):
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(out_dir, f"snapshot_{stamp}.json")
    with open(path, "w") as f:
        json.dump(snap, f, indent=2)
    return path


# --------------------------------------------------------------------------- #
# Demo (non-interactive showcase)
# --------------------------------------------------------------------------- #
def run_demo():
    """Scripted, non-interactive showcase of the real features. Exits 0."""
    if _RICH:
        _console.rule(f"[bold blue]{APP_NAME} — demo[/]")
    else:
        _p(f"=== {APP_NAME} — demo ===")

    # 1) Structured snapshot via psutil
    snap = collect(cpu_interval=0.2)

    # 2) Render ONE dashboard snapshot (no infinite refresh)
    print_snapshot(snap)

    # 3) Exercise the real Sensor class end-to-end (text report)
    report = sensor_text_report()
    report_lines = [ln for ln in report.splitlines() if ln.strip()]
    if _RICH:
        _console.print(Panel(
            "\n".join(strip_ansi(ln) for ln in report_lines[:6]) + "\n  ...",
            title="Sensor.Start_Sensor() text report (first lines)",
            border_style="green"))
    else:
        _p("-- Sensor.Start_Sensor() text report (first lines) --")
        for ln in report_lines[:6]:
            _p(strip_ansi(ln))

    # 4) Write a JSON snapshot to ./reports and read it back
    path = write_json_report(snap)
    with open(path) as f:
        reloaded = json.load(f)

    # 5) Clear summary
    summary = [
        f"CPU {snap['cpu']['percent']:.1f}%  "
        f"({snap['cpu']['count_physical'] or '?'}c/{snap['cpu']['count_logical']}t)",
        f"Memory {snap['memory']['percent']:.1f}% of {snap['memory']['total_gb']:.1f} GB",
        f"Disk {snap['disk'].get('percent', '?')}% on {snap['disk']['path']}",
        f"Temps sampled: {len(snap['temperatures'])}   "
        f"Battery: {snap['battery']['percent'] if snap['battery'] else 'n/a'}",
        f"Uptime {snap['uptime']['human'] if snap['uptime'] else '?'}   "
        f"Users {len(snap['users'])}",
        f"JSON snapshot -> {os.path.relpath(path)} "
        f"({len(json.dumps(reloaded))} bytes, reloaded OK)",
    ]
    if _RICH:
        _console.print(Panel("\n".join(summary), title="[bold]Demo summary[/]",
                             border_style="cyan"))
        _console.print("[bold green]Demo complete — all features exercised, exit 0.[/]")
    else:
        _p("-- Demo summary --")
        for s in summary:
            _p("  " + s)
        _p("Demo complete — all features exercised, exit 0.")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser():
    p = argparse.ArgumentParser(
        prog="dashboard.py",
        description=f"{APP_NAME} — {TAGLINE}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Run with no arguments for the interactive menu.",
    )
    p.add_argument("--demo", action="store_true",
                   help="Non-interactive showcase: one snapshot + real Sensor report, then exit 0.")
    p.add_argument("--live", action="store_true",
                   help="Auto-refreshing live dashboard until 'q' / Ctrl-C.")
    p.add_argument("--snapshot", action="store_true",
                   help="Render a single snapshot and exit.")
    p.add_argument("--json", action="store_true",
                   help="Print a structured JSON snapshot to stdout and exit.")
    p.add_argument("--interval", type=float, default=2.0,
                   help="Seconds between refreshes in --live (default: 2.0).")
    p.add_argument("--disk-path", default="/",
                   help="Filesystem path for disk usage (default: /).")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.demo:
            return run_demo()
        if args.json:
            print(json.dumps(collect(args.disk_path, cpu_interval=0.2), indent=2))
            return 0
        if args.snapshot:
            print_snapshot(collect(args.disk_path, cpu_interval=0.3))
            return 0
        if args.live:
            run_live(interval=args.interval, disk_path=args.disk_path)
            return 0
        return interactive_menu()
    except KeyboardInterrupt:
        _p("\nInterrupted — exiting.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
