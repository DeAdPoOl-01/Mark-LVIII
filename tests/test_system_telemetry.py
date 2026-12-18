"""System snapshots include useful Windows telemetry without failing on absent sensors."""

import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

try:
    from actions import system_monitor as monitor
except ModuleNotFoundError:
    monitor = None


@unittest.skipIf(monitor is None, "psutil is not installed in this test environment")
class SystemTelemetryTests(unittest.TestCase):
    def test_low_disk_and_unplugged_battery_generate_alerts(self):
        monitor_instance = monitor.SystemMonitor({
            "cpu": 101.0,
            "ram": 101.0,
            "temp": 1000.0,
            "gpu": 101.0,
            "disk": 80.0,
            "battery": 20.0,
        })
        battery = SimpleNamespace(percent=12.0, power_plugged=False)
        disk = SimpleNamespace(percent=95.0)
        with (
            patch.object(monitor.psutil, "cpu_percent", return_value=5.0),
            patch.object(monitor.psutil, "virtual_memory",
                         return_value=SimpleNamespace(percent=20.0)),
            patch.object(monitor.psutil, "disk_usage", return_value=disk),
            patch.object(monitor.psutil, "sensors_battery", return_value=battery),
            patch.object(monitor, "_get_cpu_temp", return_value=35.0),
            patch.object(monitor, "_get_gpu_usage", return_value=10.0),
            patch.object(monitor_instance, "_can_alert", return_value=True),
        ):
            alert = monitor_instance.check()
        self.assertIn("System drive is 95% full", alert)
        self.assertIn("Battery is low (12%)", alert)

    def test_snapshot_includes_disk_network_battery_and_top_processes(self):
        memory = SimpleNamespace(
            percent=42.0, used=4 * 1024**3,
            available=6 * 1024**3, total=10 * 1024**3,
        )
        disk = SimpleNamespace(
            percent=60.0, used=60 * 1024**3,
            free=40 * 1024**3, total=100 * 1024**3,
        )
        network = SimpleNamespace(bytes_sent=1234, bytes_recv=5678)
        battery = SimpleNamespace(percent=77.5, power_plugged=True, secsleft=-1)
        swap = SimpleNamespace(percent=10.0, used=1 * 1024**3, total=10 * 1024**3)

        class FakeProcess:
            def __init__(self, pid, name, rss, pct):
                self.info = {
                    "pid": pid,
                    "name": name,
                    "memory_info": SimpleNamespace(rss=rss),
                    "memory_percent": pct,
                }

        processes = [
            FakeProcess(10, "browser.exe", 500 * 1024**2, 5.0),
            FakeProcess(20, "jarvis.exe", 200 * 1024**2, 2.0),
        ]
        with (
            patch.object(monitor.psutil, "cpu_percent", return_value=18.5),
            patch.object(monitor.psutil, "virtual_memory", return_value=memory),
            patch.object(monitor.psutil, "disk_usage", return_value=disk),
            patch.object(monitor.psutil, "net_io_counters", return_value=network),
            patch.object(monitor.psutil, "sensors_battery", return_value=battery),
            patch.object(monitor.psutil, "swap_memory", return_value=swap),
            patch.object(monitor.psutil, "process_iter", return_value=processes),
            patch.object(monitor.psutil, "pids", return_value=[1, 2, 3]),
            patch.object(monitor.psutil, "cpu_count", return_value=8),
            patch.object(monitor.psutil, "boot_time", return_value=time.time() - 3600),
            patch.object(monitor, "_get_cpu_temp", return_value=52.0),
            patch.object(monitor, "_get_gpu_usage", return_value=35.0),
        ):
            status = monitor.get_system_status()

        self.assertEqual(status["cpu_percent"], 18.5)
        self.assertEqual(status["cpu_cores"], 8)
        self.assertEqual(status["disk"]["percent"], 60.0)
        self.assertEqual(status["network"]["bytes_received"], 5678)
        self.assertTrue(status["battery"]["plugged_in"])
        self.assertEqual(status["top_processes"][0]["name"], "browser.exe")
        self.assertEqual(status["process_count"], 3)


if __name__ == "__main__":
    unittest.main()
