"""Tests for the SysMonitor dashboard launcher.

These run fully offline and never leave a blocking process behind.
"""
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PY = sys.executable
DASH = os.path.join(HERE, "dashboard.py")


# --------------------------------------------------------------------------- #
# Library-level checks
# --------------------------------------------------------------------------- #
def test_collect_returns_expected_keys():
    import dashboard
    snap = dashboard.collect(cpu_interval=0.0)
    for key in ("cpu", "memory", "disk", "network", "temperatures",
                "battery", "uptime", "users", "os", "timestamp"):
        assert key in snap
    assert isinstance(snap["cpu"]["percent"], (int, float))
    assert snap["memory"]["total_gb"] > 0


def test_bar_and_severity():
    import dashboard
    assert dashboard._bar(0, 10) == "-" * 10
    assert dashboard._bar(100, 10) == "#" * 10
    assert dashboard._sev(95) == "red"
    assert dashboard._sev(75) == "yellow"
    assert dashboard._sev(10) == "green"


def test_write_json_report_roundtrips(tmp_path):
    import dashboard
    snap = dashboard.collect(cpu_interval=0.0)
    path = dashboard.write_json_report(snap, out_dir=str(tmp_path))
    assert os.path.exists(path)
    with open(path) as f:
        assert json.load(f)["memory"]["total_gb"] == snap["memory"]["total_gb"]


def test_sensor_text_report_uses_real_sensor():
    import dashboard
    report = dashboard.sensor_text_report()
    assert "CPU Usage" in report


# --------------------------------------------------------------------------- #
# Subprocess contract: --demo exits 0
# --------------------------------------------------------------------------- #
def test_demo_exits_zero():
    proc = subprocess.run([PY, DASH, "--demo"], capture_output=True,
                          text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "Demo complete" in proc.stdout
    assert "Traceback" not in proc.stderr


# --------------------------------------------------------------------------- #
# Subprocess contract: piped/EOF stdin exits promptly with bounded output
# --------------------------------------------------------------------------- #
def test_eof_stdin_exits_promptly():
    proc = subprocess.run([PY, DASH], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=12)
    assert proc.returncode == 0
    assert len(proc.stdout) < 1_000_000  # well under 1 MB


def test_json_mode_valid_json():
    proc = subprocess.run([PY, DASH, "--json"], capture_output=True,
                          text=True, timeout=15)
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert "cpu" in data and "memory" in data


def test_help_exits_zero():
    proc = subprocess.run([PY, DASH, "--help"], capture_output=True,
                          text=True, timeout=10)
    assert proc.returncode == 0
    assert "--demo" in proc.stdout
