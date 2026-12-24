"""產生合成（synthetic）營運資料，供作品集 demo 使用。

所有資料皆為程式隨機生成（固定種子、可重現），不含任何真實公司資料。
情境：一個虛構的電商營運團隊，每日訂單來自多個通路與地區，
需要快速查看營收、通路表現、異常與商品排行。

輸出：
- data/orders.csv        訂單明細
- data/ad_spend.csv      每日各通路廣告花費
- data/ops.db            同上兩張表的 SQLite 版本
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261225
DAYS = 180
DATA_DIR = Path(__file__).parent / "data"

CHANNELS = {
    # 通路: (訂單占比, 平均客單價倍率, 廣告花費占營收比)
    "官網": (0.34, 1.15, 0.08),
    "蝦皮": (0.28, 0.85, 0.12),
    "momo": (0.18, 0.95, 0.10),
    "LINE購物": (0.12, 0.90, 0.14),
    "實體門市": (0.08, 1.25, 0.00),
}
REGIONS = {"北部": 0.46, "中部": 0.24, "南部": 0.22, "東部與離島": 0.08}
CATEGORIES = {
    # 品類: (占比, 價格區間, 退貨率, 代表商品)
    "3C配件": (0.30, (299, 2490), 0.045, ["無線耳機", "手機殼", "快充線", "行動電源"]),
    "居家生活": (0.26, (199, 1890), 0.060, ["香氛蠟燭", "收納盒", "LED檯燈", "保溫瓶"]),
    "美妝保養": (0.22, (349, 2990), 0.035, ["保濕精華", "防曬乳", "面膜組", "洗面乳"]),
    "食品飲品": (0.14, (149, 990), 0.015, ["精品咖啡豆", "堅果禮盒", "氣泡水", "燕麥棒"]),
    "服飾配件": (0.08, (399, 3490), 0.110, ["素色T恤", "帆布包", "棒球帽", "運動襪"]),
}


def _daily_order_volume(rng: np.random.Generator, day_index: int, d: date) -> int:
    """每日訂單量：基礎量 + 成長趨勢 + 星期效應 + 檔期尖峰 + 噪聲。"""
    base = 210
    trend = 1.0 + day_index * 0.0016  # 半年約成長 29%
    weekday_factor = {0: 0.92, 1: 0.95, 2: 1.00, 3: 1.04, 4: 1.10, 5: 1.22, 6: 1.15}[d.weekday()]
    promo = 1.0
    if d.day in (11, 12) or (d.month == 11 and 10 <= d.day <= 12):  # 雙11 檔期
        promo = 1.85
    elif d.day == 25:  # 每月 25 日活動
        promo = 1.35
    noise = rng.normal(1.0, 0.07)
    return max(40, int(base * trend * weekday_factor * promo * noise))


def generate(end_date: date | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    end = end_date or date.today()
    start = end - timedelta(days=DAYS - 1)

    channel_names = list(CHANNELS)
    channel_probs = np.array([CHANNELS[c][0] for c in channel_names])
    channel_probs /= channel_probs.sum()
    region_names = list(REGIONS)
    region_probs = np.array([REGIONS[r] for r in region_names])
    region_probs /= region_probs.sum()
    cat_names = list(CATEGORIES)
    cat_probs = np.array([CATEGORIES[c][0] for c in cat_names])
    cat_probs /= cat_probs.sum()

    # 預先挑幾個「異常日」：某通路訂單驟降（模擬通路故障/活動下線）
    anomaly_days = {DAYS - 6: "蝦皮", DAYS - 23: "官網", DAYS - 47: "LINE購物"}

    rows: list[dict] = []
    ad_rows: list[dict] = []
    order_seq = 0

    for i in range(DAYS):
        d = start + timedelta(days=i)
        n = _daily_order_volume(rng, i, d)
        channels = rng.choice(channel_names, size=n, p=channel_probs)
        regions = rng.choice(region_names, size=n, p=region_probs)
        cats = rng.choice(cat_names, size=n, p=cat_probs)

        if i in anomaly_days:  # 異常日：該通路 85% 訂單消失（模擬通路故障）
            keep = ~((channels == anomaly_days[i]) & (rng.random(n) < 0.85))
            channels, regions, cats = channels[keep], regions[keep], cats[keep]
            n = len(channels)

        day_revenue_by_channel: dict[str, float] = {}
        for ch, rg, cat in zip(channels, regions, cats):
            _, (lo, hi), return_rate, products = CATEGORIES[cat]
            product = products[rng.integers(len(products))]
            unit_price = float(rng.uniform(lo, hi)) * CHANNELS[ch][1]
            qty = int(rng.choice([1, 1, 1, 2, 2, 3]))
            revenue = round(unit_price * qty, 2)
            returned = bool(rng.random() < return_rate)
            order_seq += 1
            rows.append(
                {
                    "order_id": f"ORD-{order_seq:06d}",
                    "date": d.isoformat(),
                    "channel": ch,
                    "region": rg,
                    "category": cat,
                    "product": product,
                    "quantity": qty,
                    "unit_price": round(unit_price, 2),
                    "revenue": revenue,
                    "returned": returned,
                }
            )
            day_revenue_by_channel[ch] = day_revenue_by_channel.get(ch, 0.0) + revenue

        for ch in channel_names:
            ratio = CHANNELS[ch][2]
            spend = day_revenue_by_channel.get(ch, 0.0) * ratio * float(rng.normal(1.0, 0.15))
            ad_rows.append(
                {"date": d.isoformat(), "channel": ch, "ad_spend": round(max(spend, 0.0), 2)}
            )

    orders = pd.DataFrame(rows)
    ad_spend = pd.DataFrame(ad_rows)
    return orders, ad_spend


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    orders, ad_spend = generate()
    orders.to_csv(DATA_DIR / "orders.csv", index=False)
    ad_spend.to_csv(DATA_DIR / "ad_spend.csv", index=False)
    with sqlite3.connect(DATA_DIR / "ops.db") as conn:
        orders.to_sql("orders", conn, if_exists="replace", index=False)
        ad_spend.to_sql("ad_spend", conn, if_exists="replace", index=False)
    print(f"orders: {len(orders):,} rows, {orders['date'].min()} ~ {orders['date'].max()}")
    print(f"ad_spend: {len(ad_spend):,} rows")
    print(f"saved to {DATA_DIR}/ (orders.csv, ad_spend.csv, ops.db)")


if __name__ == "__main__":
    main()
