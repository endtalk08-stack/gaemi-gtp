from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
UNIT = ROOT / "ops/systemd/gaemigtp-kiwoom-us-value.service"
TIMER = ROOT / "ops/systemd/gaemigtp-kiwoom-us-value.timer"
BACKUP = ROOT / "ops/backups/systemd/20261130/gaemigtp-kiwoom-us-value.service.original"

class ChartBootstrapDisabledTests(unittest.TestCase):
    def test_original_service_is_backed_up_byte_for_byte(self):
        self.assertEqual(BACKUP.read_bytes().replace(
            b"OnSuccess=gaemigtp-kiwoom-us-chart-bootstrap.service\n", b""),
            UNIT.read_bytes())

    def test_top20_service_no_longer_triggers_chart_bootstrap(self):
        self.assertNotIn(b"OnSuccess=gaemigtp-kiwoom-us-chart-bootstrap.service",
                         UNIT.read_bytes())
        self.assertIn(b"backend.kiwoom_us_value_collector", UNIT.read_bytes())

    def test_top20_five_minute_timer_is_unchanged(self):
        self.assertEqual(TIMER.read_text(encoding="utf-8"),
            "[Unit]\nDescription=Refresh shared US trading-value Top20 every five minutes\n\n"
            "[Timer]\nOnCalendar=*-*-* *:0/5:00\nPersistent=false\n"
            "Unit=gaemigtp-kiwoom-us-value.service\n\n[Install]\nWantedBy=timers.target\n")

if __name__ == "__main__":
    unittest.main()
