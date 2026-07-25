"""Test suite for SysMonitor and server_logs.

Runs fully offline: psutil calls are exercised on the real host for smoke tests
and mocked where a deterministic assertion is needed.
"""
import importlib
import logging
import os
import sys
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import SysMonitor  # noqa: E402
import server_logs  # noqa: E402
from SysMonitor import Sensor, strip_ansi, main  # noqa: E402
from server_logs import Logs  # noqa: E402


# --------------------------------------------------------------------------- #
# Smoke / import tests
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("modname", ["SysMonitor", "server_logs"])
def test_module_imports(modname):
    mod = importlib.import_module(modname)
    assert mod is not None


def test_arg_parser_builds():
    parser = SysMonitor.build_arg_parser()
    args = parser.parse_args(["-c", "-i", "3", "-n", "2", "-d", "/", "--no-color", "-q"])
    assert args.continuous is True
    assert args.interval == 3
    assert args.iterations == 2
    assert args.no_color is True
    assert args.quiet is True


# --------------------------------------------------------------------------- #
# Pure logic
# --------------------------------------------------------------------------- #
def test_strip_ansi_removes_color_codes():
    colored = "[[35m*[0m] Hello [31mworld[0m"
    assert strip_ansi(colored) == "[*] Hello world"


def test_strip_ansi_noop_on_plain_text():
    assert strip_ansi("plain text") == "plain text"


# --------------------------------------------------------------------------- #
# Sensor behavior
# --------------------------------------------------------------------------- #
@pytest.fixture
def sensor():
    s = Sensor(no_color=True)
    yield s
    s.close()


def test_no_color_strips_escapes_from_returned_lines(sensor):
    line = sensor._log("[[35m*[0m] token", "debug", verbose=False)
    assert "" not in line
    assert line == "[*] token"


def test_disk_checker_uses_directory_keyword(sensor):
    """Regression: _run_all_checks must pass a real path, never the verbose bool."""
    captured = {}

    def fake_disk_usage(path):
        captured["path"] = path
        return SimpleNamespace(total=1000, used=400, free=600, percent=40.0)

    with mock.patch.object(SysMonitor.psutil, "disk_usage", side_effect=fake_disk_usage):
        out = sensor._run_all_checks(verbose=False, disk_path="/")
    assert captured["path"] == "/"        # not True, not 1
    assert "Disk Usage: 40.0%" in out


def test_disk_checker_respects_custom_path(sensor):
    with mock.patch.object(SysMonitor.psutil, "disk_usage") as m:
        m.return_value = SimpleNamespace(total=1, used=1, free=0, percent=100.0)
        sensor.Disk_Checker(directory="/tmp", verbose=False)
    m.assert_called_once_with("/tmp")


def test_logged_users_handles_none_host(sensor):
    fake_user = SimpleNamespace(name="alice", terminal="tty1", host=None,
                                started=0.0)
    with mock.patch.object(SysMonitor.psutil, "users", return_value=[fake_user]):
        out = sensor.Logged_Users(verbose=False)
    assert "Host: Local" in out
    assert "alice" in out


def test_logged_users_uses_host_when_present(sensor):
    fake_user = SimpleNamespace(name="bob", terminal="pts/0",
                                host="10.0.0.5", started=0.0)
    with mock.patch.object(SysMonitor.psutil, "users", return_value=[fake_user]):
        out = sensor.Logged_Users(verbose=False)
    assert "Host: 10.0.0.5" in out


# --------------------------------------------------------------------------- #
# Continuous loop
# --------------------------------------------------------------------------- #
def test_continuous_mode_respects_iterations(sensor):
    calls = []
    with mock.patch.object(sensor, "_run_all_checks",
                           side_effect=lambda **kw: calls.append(1) or "report"):
        with mock.patch.object(SysMonitor.time, "sleep") as sleep:
            result = sensor.Start_Sensor(continuous_monitoring=True,
                                         interval=0, verbose=False, iterations=3)
    assert len(calls) == 3
    assert result == "report"
    # sleeps between passes only, i.e. iterations - 1
    assert sleep.call_count == 2


def test_continuous_mode_keyboardinterrupt_exits_cleanly(sensor):
    def boom(**kw):
        raise KeyboardInterrupt
    with mock.patch.object(sensor, "_run_all_checks", side_effect=boom):
        result = sensor.Start_Sensor(continuous_monitoring=True,
                                     interval=0, verbose=False, iterations=5)
    assert result is None  # interrupted before first result stored


def test_single_pass_returns_string(sensor):
    with mock.patch.object(sensor, "_run_all_checks", return_value="one"):
        assert sensor.Start_Sensor(continuous_monitoring=False) == "one"


# --------------------------------------------------------------------------- #
# server_logs.Logs
# --------------------------------------------------------------------------- #
def test_logs_close_releases_handlers(tmp_path):
    log = Logs(main_log_file=str(tmp_path / "main.log"))
    log.LogEngine(str(tmp_path / "sub"), "named")
    assert log.main_logger.handlers
    assert log.logger.handlers
    log.close()
    assert log.main_logger.handlers == []
    assert log.logger.handlers == []


def test_logs_resolve_path_adds_extension(tmp_path):
    log = Logs(main_log_file=str(tmp_path / "m.log"))
    try:
        resolved = log.resolve_log_path(str(tmp_path / "noext"))
        assert resolved.endswith(".log")
    finally:
        log.close()


def test_logs_construct_path_creates_dirs(tmp_path):
    log = Logs(main_log_file=str(tmp_path / "m.log"))
    try:
        full = log.construct_path(str(tmp_path / "folder"), "file")
        assert full.endswith("file.log")
        assert os.path.isdir(os.path.dirname(full))
    finally:
        log.close()


# --------------------------------------------------------------------------- #
# main() entry point
# --------------------------------------------------------------------------- #
def test_main_single_pass_quiet(capsys):
    result = main(["--quiet", "--no-color", "-d", "/"])
    assert isinstance(result, str)
    captured = capsys.readouterr()
    # quiet mode prints the assembled report exactly once
    assert "CPU Usage" in captured.out
