"""本機 demo 模式：不需 Telegram token，跑全部報表並存範例輸出到 samples/。

用法：
    python3 demo.py

面試展示時可以直接開 samples/ 裡的文字與圖表，或現場跑這支程式。
"""

from __future__ import annotations

from pathlib import Path

from generate_data import DATA_DIR, main as generate_main
from reports import REPORTS, load_data

SAMPLES_DIR = Path(__file__).parent / "samples"


def main() -> None:
    if not (DATA_DIR / "orders.csv").exists():
        print("尚無資料，先產生合成資料…")
        generate_main()

    orders, ad_spend = load_data()
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    chart_dir = SAMPLES_DIR / "charts"

    for key, (label, fn) in REPORTS.items():
        report = fn(orders, ad_spend, chart_dir=chart_dir)
        text_path = SAMPLES_DIR / f"{key}.txt"
        text_path.write_text(report.text + "\n", encoding="utf-8")
        print("=" * 60)
        print(report.text)
        print(f"→ 文字：{text_path}")
        if report.chart_path:
            print(f"→ 圖表：{report.chart_path}")

    print("=" * 60)
    print(f"全部 {len(REPORTS)} 份報表完成，範例輸出在 {SAMPLES_DIR}/")


if __name__ == "__main__":
    main()
