import argparse
import datetime
import re
import time
import psutil
import platform
import os
from server_logs import Logs


_ANSI_RE = re.compile("\x1b\\[[0-9;]*m")


def strip_ansi(text):
    """Remove ANSI color escape sequences from a string."""
    return _ANSI_RE.sub("", text)


class Sensor:
    
    def __init__(self, no_color=False):
        self.no_color = no_color
        self.Logger_server_SysMonitor = Logs()
        self.Logger_server_SysMonitor.LogEngine("Core_Server_Logs", "SysMonitor")

    def _log(self, line, level="debug", verbose=True):
        """Helper: log and/or store line based on verbose flag."""
        if self.no_color:
            line = strip_ansi(line)
        if verbose:
            self.Logger_server_SysMonitor.print_and_log(line, level)
        return line

    def close(self):
        """Release logging file handlers held by the underlying Logs engine."""
        self.Logger_server_SysMonitor.close()

    def CPU_Checker(self, verbose=False):
        output = []
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            output.append(self._log(f"[\u001b[35m*\u001b[0m] CPU Usage: {cpu_percent}%\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error checking CPU usage: {e}", "error", verbose))
        return "\n".join(output)

    def Uptime(self, verbose=False):
        output = []
        try:
            uptime = round(time.time() - psutil.boot_time())
            output.append(self._log(f"[\u001b[35m*\u001b[0m] System Uptime: {datetime.timedelta(seconds=uptime)}\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error checking system uptime: {e}", "error", verbose))
        return "\n".join(output)

    def Component_Temp_Checker(self, verbose=False):
        output = []
        try:
            if not hasattr(psutil, "sensors_temperatures"):
                output.append(self._log("[\u001b[31m!\u001b[0m] Temperature sensor data not available on this system.", "error", verbose))
                return "\n".join(output)
            
            details = psutil.sensors_temperatures()
            if not details:
                output.append(self._log("[\u001b[31m!\u001b[0m] No temperature data detected.", "error", verbose))
                return "\n".join(output)
    
            output.append(self._log("[\u001b[35m*\u001b[0m] Component Temperatures:", "debug", verbose))
            for i, (sensor, readings) in enumerate(details.items()):
                output.append(self._log(f"    [\u001b[36m{i+1}\u001b[0m] Sensor: {sensor}", "debug", verbose))
                if readings:
                    for check in readings:
                        label = check.label if check.label else "Unnamed"
                        output.append(self._log(
                            f"        \u001b[36m├──\u001b[0m {label}: {check.current}°C "
                            f"(High: {check.high if check.high else 'N/A'}°C, Critical: {check.critical if check.critical else 'N/A'}°C)",
                            "debug", verbose
                        ))
                    output.append(self._log("\n", "debug", verbose))
                else:
                    output.append(self._log(f"        \u001b[36m├──\u001b[0m No data available for {sensor}.", "error", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error checking component temperatures: {e}", "error", verbose))
        return "\n".join(output)

    def Battery_Checker(self, verbose=False):
        output = []
        try:
            output.append(self._log("[\u001b[35m*\u001b[0m] Battery: ", "debug", verbose))
            if not hasattr(psutil, "sensors_battery"):
                output.append(self._log("    Battery information not available on this system.", "debug", verbose))
                return "\n".join(output)
            
            battery_details = psutil.sensors_battery()
            if battery_details is None:
                output.append(self._log("        \u001b[36m├──\u001b[0m No battery detected or system does not support battery status", "debug", verbose))
                return "\n".join(output)
            
            power_plugged = getattr(battery_details, 'power_plugged', False)
            battery_percent = getattr(battery_details, 'percent', None)
            secsleft = getattr(battery_details, 'secsleft', psutil.POWER_TIME_UNLIMITED)
            
            if power_plugged:
                output.append(self._log("        \u001b[36m├──\u001b[0m Power Plugged ", "debug", verbose))
                output.append(self._log("        \u001b[36m├──\u001b[0m Status: %s" % ("Charging" if battery_percent is not None and battery_percent < 100 else "Fully charged"), verbose=verbose))
            else:
                output.append(self._log("        \u001b[36m├──\u001b[0m Power Unplugged ", "debug", verbose))
                output.append(self._log("        \u001b[36m├──\u001b[0m Status: Discharging", "debug", verbose))
            
            if battery_percent is not None:
                output.append(self._log("        \u001b[36m├──\u001b[0m Battery Percentage: %s%%" % round(battery_percent, 2), verbose=verbose))
            else:
                output.append(self._log("        \u001b[36m├──\u001b[0m Battery percentage could not be retrieved", "debug", verbose))
            
            if secsleft in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN):
                output.append(self._log("        \u001b[36m├──\u001b[0m Time Left: Not available", "debug", verbose))
            else:
                output.append(self._log("        \u001b[36m├──\u001b[0m Time Left: %s seconds" % secsleft, verbose=verbose))
            
            output.append(self._log("\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Error retrieving battery information: {e}", "error", verbose))
        return "\n".join(output)

    def Fan_Checker(self, verbose=False):
        output = []
        try:
            if not hasattr(psutil, "sensors_fans"):
                output.append(self._log("[\u001b[31m!\u001b[0m] Fan sensor data not available on this system.", "error", verbose))
                return "\n".join(output)
    
            details = psutil.sensors_fans()
            if not details:
                output.append(self._log("[\u001b[31m!\u001b[0m] No fan data detected.", "error", verbose))
                return "\n".join(output)
    
            output.append(self._log("[\u001b[35m*\u001b[0m] Fan Status:", "debug", verbose))
            for fan_name, readings in details.items():
                output.append(self._log(f"    \u001b[36m├──\u001b[0m Fan Controller: {fan_name}", "debug", verbose))
                if readings:
                    for fan in readings:
                        output.append(self._log(f"        \u001b[36m├──\u001b[0m {fan.label or 'Unnamed'}: {fan.current} RPM", "debug", verbose))
                else:
                    output.append(self._log("        \u001b[36m├──\u001b[0m No data available.", "error", verbose))
            output.append(self._log("\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error checking fan status: {e}", "error", verbose))
        return "\n".join(output)

    def Brightness_checker(self, verbose=False):
        output = []
        if platform.system() == "Linux":
            backlight_path = "/sys/class/backlight/"
            try:
                if not os.path.exists(backlight_path):
                    raise FileNotFoundError("Backlight path not found")
                
                dirs = [d for d in os.listdir(backlight_path) if os.path.isdir(os.path.join(backlight_path, d))]
                if not dirs:
                    raise FileNotFoundError("No backlight devices found")
                
                for device in dirs:
                    brightness_file = os.path.join(backlight_path, device, "brightness")
                    max_brightness_file = os.path.join(backlight_path, device, "max_brightness")
                    
                    if os.path.exists(brightness_file) and os.path.exists(max_brightness_file):
                        try:
                            with open(brightness_file, 'r') as bf, open(max_brightness_file, 'r') as mbf:
                                b_val = bf.read().strip()
                                max_val = mbf.read().strip()
                                
                                if not b_val.isdigit() or not max_val.isdigit():
                                    raise ValueError("Brightness values are not valid integers")
                                
                                brightness = int(b_val) / int(max_val) * 100
                                output.append(self._log(f"[\u001b[35m*\u001b[0m] Brightness ({device}): {brightness:.2f}%", "debug", verbose))
                        except (ValueError, PermissionError) as e:
                            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error reading brightness for {device}: {e}", "error", verbose))
                        break
            except Exception as e:
                output.append(self._log(f"[\u001b[31m!\u001b[0m] Error checking brightness: {e}", "error", verbose))
        else:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Brightness checking not supported on {platform.system()}", "error", verbose))
        return "\n".join(output)

    def Memory_Checker(self, verbose=False):
        output = []
        try:
            mem = psutil.virtual_memory()
            output.append(self._log("\n[\u001b[35m*\u001b[0m] Memory Usage:", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Total Memory: {mem.total / (1024 ** 3):.2f} GB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Used Memory: {mem.used / (1024 ** 3):.2f} GB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Free Memory: {mem.available / (1024 ** 3):.2f} GB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Memory Usage: {mem.percent}%\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error retrieving memory information: {e}", "error", verbose))
        return "\n".join(output)

    def Disk_Checker(self, directory='/', verbose=False):
        output = []
        try:
            disk = psutil.disk_usage(directory)
            output.append(self._log("\n[\u001b[35m*\u001b[0m] Disk Usage:", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Total Disk: {disk.total / (1024 ** 3):.2f} GB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Used Disk: {disk.used / (1024 ** 3):.2f} GB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Free Disk: {disk.free / (1024 ** 3):.2f} GB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Disk Usage: {disk.percent}%\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error retrieving disk usage: {e}", "error", verbose))
        return "\n".join(output)

    def Network_Checker(self, verbose=False):
        output = []
        try:
            net = psutil.net_io_counters()
            output.append(self._log("\n[\u001b[35m*\u001b[0m] Network Usage:", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Data Sent: {net.bytes_sent / (1024 ** 2):.2f} MB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Data Received: {net.bytes_recv / (1024 ** 2):.2f} MB", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Packets Sent: {net.packets_sent}", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Packets Received: {net.packets_recv}\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error retrieving network information: {e}", "error", verbose))
        return "\n".join(output)

    def OS_Info(self, verbose=False):
        output = []
        try:
            output.append(self._log("\n[\u001b[35m*\u001b[0m] Operating System Information:", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m System: {platform.system()}", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Release: {platform.release()}", "debug", verbose))
            output.append(self._log(f"    \u001b[36m├──\u001b[0m Version: {platform.version()}\n", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error retrieving OS information: {e}", "error", verbose))
        return "\n".join(output)

    def Logged_Users(self, verbose=False):
        output = []
        try:
            users = psutil.users()
            if not users:
                output.append(self._log("[\u001b[35m*\u001b[0m] No users are currently logged in.", "debug", verbose))
                return "\n".join(output)
            
            output.append(self._log("\n[\u001b[35m*\u001b[0m] Logged-in Users:", "debug", verbose))
            for index, user in enumerate(users):
                start_time = datetime.datetime.fromtimestamp(user.started).strftime("%Y-%m-%d %H:%M:%S")
                output.append(self._log(f"    \u001b[36m├──\u001b[0m User {index+1}: {user.name}", "debug", verbose))
                output.append(self._log(f"    \u001b[36m│   ├──\u001b[0m Terminal: {user.terminal or 'N/A'}", "debug", verbose))
                output.append(self._log(f"    \u001b[36m│   ├──\u001b[0m Host: {user.host if (user.host or '').strip() else 'Local'}", "debug", verbose))
                output.append(self._log(f"    \u001b[36m│   ├──\u001b[0m Login Time: {start_time}", "debug", verbose))
            output.append(self._log("", "debug", verbose))
        except Exception as e:
            output.append(self._log(f"[\u001b[31m!\u001b[0m] Error retrieving logged-in users: {e}", "error", verbose))
        return "\n".join(output)

    def Start_Sensor(self, continuous_monitoring=False, interval=5, verbose=False,
                     iterations=None, disk_path='/'):
        """Run the full set of checks once, or repeatedly in continuous mode.

        In continuous mode the loop runs forever by default, sleeping ``interval``
        seconds between passes. Pass ``iterations`` to cap the number of passes
        (useful for tests). A KeyboardInterrupt exits cleanly and returns the last
        collected result.
        """
        if not continuous_monitoring:
            return self._run_all_checks(verbose=verbose, disk_path=disk_path)

        result = None
        count = 0
        try:
            while iterations is None or count < iterations:
                result = self._run_all_checks(verbose=verbose, disk_path=disk_path)
                count += 1
                if iterations is not None and count >= iterations:
                    break
                time.sleep(interval)
        except KeyboardInterrupt:
            self._log("\n[\u001b[35m*\u001b[0m] Monitoring stopped by user.", "debug", verbose)
        return result

    def _run_all_checks(self, verbose=False, disk_path='/'):
        results = []
        results.append(self.Uptime(verbose))
        results.append(self.CPU_Checker(verbose))
        results.append(self.Component_Temp_Checker(verbose))
        results.append(self.Battery_Checker(verbose))
        results.append(self.Fan_Checker(verbose))
        results.append(self.Brightness_checker(verbose))
        results.append(self.Memory_Checker(verbose))
        results.append(self.Disk_Checker(directory=disk_path, verbose=verbose))
        results.append(self.Network_Checker(verbose))
        results.append(self.OS_Info(verbose))
        results.append(self.Logged_Users(verbose))
        return "\n".join(filter(None, results))


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="SysMonitor - a psutil-based local system-monitoring CLI."
    )
    parser.add_argument("-c", "--continuous", action="store_true",
                        help="Run continuously, polling every --interval seconds.")
    parser.add_argument("-i", "--interval", type=float, default=5,
                        help="Seconds to wait between passes in continuous mode (default: 5).")
    parser.add_argument("-n", "--iterations", type=int, default=None,
                        help="Cap the number of passes in continuous mode (default: unlimited).")
    parser.add_argument("-d", "--disk-path", default="/",
                        help="Filesystem path to report disk usage for (default: /).")
    parser.add_argument("--no-color", action="store_true",
                        help="Strip ANSI color codes from output and log files.")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Suppress live logging/printing; only print the final collected report.")
    return parser


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    # In quiet mode we still want the returned report, just not the streamed lines.
    verbose = not args.quiet
    sensor = Sensor(no_color=args.no_color)
    try:
        result = sensor.Start_Sensor(
            continuous_monitoring=args.continuous,
            interval=args.interval,
            verbose=verbose,
            iterations=args.iterations,
            disk_path=args.disk_path,
        )
        if args.quiet and result:
            print(result)
    finally:
        sensor.close()
    return result


if __name__ == "__main__":
    main()
