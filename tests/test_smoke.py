"""Smoke tests：資料產生 + 五份報表都能跑完且有內容。

執行：python3 -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import generate_data
import reports


class TestSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orders, cls.ad_spend = generate_data.generate()
        cls.orders["net_revenue"] = cls.orders["revenue"].where(
            ~cls.orders["returned"], 0.0
        )
        # reports 函式預期 date 為 datetime
        import pandas as pd

        cls.orders["date"] = pd.to_datetime(cls.orders["date"])
        cls.ad_spend["date"] = pd.to_datetime(cls.ad_spend["date"])

    def test_data_shape(self):
        self.assertGreater(len(self.orders), 10_000)
        self.assertEqual(
            set(self.orders["channel"]), set(generate_data.CHANNELS)
        )
        self.assertTrue((self.orders["revenue"] > 0).all())

    def test_all_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart_dir = Path(tmp)
            for key, (_label, fn) in reports.REPORTS.items():
                with self.subTest(report=key):
                    report = fn(self.orders, self.ad_spend, chart_dir=chart_dir)
                    self.assertTrue(report.text.strip())
                    self.assertIsNotNone(report.chart_path)
                    self.assertTrue(Path(report.chart_path).exists())
                    self.assertGreater(Path(report.chart_path).stat().st_size, 5_000)

    def test_anomaly_finds_injected_drops(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = reports.anomaly_detection(
                self.orders, self.ad_spend, chart_dir=Path(tmp)
            )
            # 產生器注入了 3 個異常日，至少應抓到 1 個
            self.assertIn("主要來自", report.text)


if __name__ == "__main__":
    unittest.main()
