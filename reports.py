"""營運報表函式庫。

每個報表函式回傳 Report(text, chart_path)：格式化文字 + 圖表 PNG（可選）。
同一套函式同時供 Telegram bot 按鈕與本機 CLI demo 使用——
這正是實務上「報表功能串接到 bot」的核心做法：邏輯只寫一次，介面可以換。

資料來源：data/orders.csv 與 data/ad_spend.csv（合成資料，見 generate_data.py）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

def _setup_cjk_font() -> None:
    """註冊系統的 CJK 字型（matplotlib 預設字型沒有中文，會變豆腐字）。"""
    import glob

    import matplotlib.font_manager as fm

    for pattern in (
        "/usr/share/fonts/**/NotoSansCJK*.ttc",
        "/usr/share/fonts/**/NotoSansTC*.otf",
        "/System/Library/Fonts/PingFang.ttc",
        "C:/Windows/Fonts/msjh.ttc",
    ):
        for path in glob.glob(pattern, recursive=True):
            try:
                fm.fontManager.addfont(path)
            except Exception:
                pass


_setup_cjk_font()


def _pick_font() -> str:
    import matplotlib.font_manager as fm

    available = {f.name for f in fm.fontManager.ttflist}
    for candidate in (
        "Noto Sans CJK TC", "Noto Sans CJK JP", "PingFang TC",
        "Microsoft JhengHei",
    ):
        if candidate in available:
            return candidate
    return "DejaVu Sans"


plt.rcParams["font.family"] = _pick_font()
plt.rcParams["axes.unicode_minus"] = False

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
CHART_DIR = BASE_DIR / "samples" / "charts"


@dataclass
class Report:
    title: str
    text: str
    chart_path: Path | None = None


def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    orders = pd.read_csv(DATA_DIR / "orders.csv", parse_dates=["date"])
    ad_spend = pd.read_csv(DATA_DIR / "ad_spend.csv", parse_dates=["date"])
    orders["net_revenue"] = orders["revenue"].where(~orders["returned"], 0.0)
    return orders, ad_spend


def _money(x: float) -> str:
    return f"NT$ {x:,.0f}"


def _pct(x: float) -> str:
    sign = "+" if x >= 0 else ""
    return f"{sign}{x * 100:.1f}%"


def _save_chart(fig: plt.Figure, name: str, chart_dir: Path) -> Path:
    chart_dir.mkdir(parents=True, exist_ok=True)
    path = chart_dir / name
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _daily(orders: pd.DataFrame) -> pd.DataFrame:
    daily = (
        orders.groupby("date")
        .agg(orders=("order_id", "count"), revenue=("net_revenue", "sum"),
             returns=("returned", "sum"))
        .reset_index()
        .sort_values("date")
    )
    daily["aov"] = daily["revenue"] / daily["orders"]
    return daily


# ---------------------------------------------------------------- 報表 1
def daily_summary(orders: pd.DataFrame, ad_spend: pd.DataFrame,
                  chart_dir: Path = CHART_DIR) -> Report:
    """最新一日營運摘要：訂單、營收、客單價、退貨率，與前一日/上週同日比較。"""
    daily = _daily(orders)
    last = daily.iloc[-1]
    prev = daily.iloc[-2]
    last_week = daily.iloc[-8]
    date_str = last["date"].strftime("%Y-%m-%d (%a)")
    return_rate = last["returns"] / last["orders"]

    lines = [
        f"📊 每日營運摘要 {date_str}",
        f"訂單數：{int(last['orders']):,}（前日 {_pct(last['orders']/prev['orders']-1)}，"
        f"上週同日 {_pct(last['orders']/last_week['orders']-1)}）",
        f"淨營收：{_money(last['revenue'])}（前日 {_pct(last['revenue']/prev['revenue']-1)}，"
        f"上週同日 {_pct(last['revenue']/last_week['revenue']-1)}）",
        f"客單價：{_money(last['aov'])}",
        f"退貨率：{return_rate * 100:.1f}%（{int(last['returns'])} 筆）",
    ]
    top_channel = (
        orders[orders["date"] == last["date"]]
        .groupby("channel")["net_revenue"].sum().idxmax()
    )
    lines.append(f"今日最大通路：{top_channel}")

    recent = daily.tail(30)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.plot(recent["date"], recent["revenue"] / 1000, marker="o", ms=3)
    ax.set_title("近 30 日淨營收（千元）")
    ax.set_ylabel("NT$ 千元")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate(rotation=30)
    chart = _save_chart(fig, "daily_summary.png", chart_dir)
    return Report("每日營運摘要", "\n".join(lines), chart)


# ---------------------------------------------------------------- 報表 2
def channel_performance(orders: pd.DataFrame, ad_spend: pd.DataFrame,
                        chart_dir: Path = CHART_DIR) -> Report:
    """近 30 日通路表現：營收、占比、成長、廣告 ROAS。"""
    max_date = orders["date"].max()
    cur = orders[orders["date"] > max_date - pd.Timedelta(days=30)]
    prev = orders[(orders["date"] <= max_date - pd.Timedelta(days=30))
                  & (orders["date"] > max_date - pd.Timedelta(days=60))]
    cur_rev = cur.groupby("channel")["net_revenue"].sum()
    prev_rev = prev.groupby("channel")["net_revenue"].sum()
    spend = (ad_spend[ad_spend["date"] > max_date - pd.Timedelta(days=30)]
             .groupby("channel")["ad_spend"].sum())
    total = cur_rev.sum()

    lines = ["🛒 通路表現（近 30 日 vs 前 30 日）"]
    for ch in cur_rev.sort_values(ascending=False).index:
        growth = cur_rev[ch] / prev_rev.get(ch, float("nan")) - 1
        roas = cur_rev[ch] / spend[ch] if spend.get(ch, 0) > 0 else float("nan")
        roas_str = f"ROAS {roas:.1f}" if roas == roas else "無廣告花費"
        lines.append(
            f"・{ch}：{_money(cur_rev[ch])}（占 {cur_rev[ch]/total*100:.1f}%，"
            f"成長 {_pct(growth)}，{roas_str}）"
        )

    fig, ax = plt.subplots(figsize=(8, 3.6))
    (cur_rev.sort_values() / 10000).plot.barh(ax=ax)
    ax.set_title("近 30 日各通路淨營收（萬元）")
    ax.set_xlabel("NT$ 萬元")
    ax.grid(axis="x", alpha=0.3)
    chart = _save_chart(fig, "channel_performance.png", chart_dir)
    return Report("通路表現", "\n".join(lines), chart)


# ---------------------------------------------------------------- 報表 3
def anomaly_detection(orders: pd.DataFrame, ad_spend: pd.DataFrame,
                      chart_dir: Path = CHART_DIR, drop_threshold: float = 0.20) -> Report:
    """異常偵測：單日訂單量較「過去 4 週同星期」中位數驟降超過門檻的日子。

    用同星期基準而非前 7 日，是為了避開週末/平日與檔期的系統性波動——
    營運現場最常見的誤報來源。
    """
    daily = _daily(orders)
    same_weekday = pd.concat(
        [daily["orders"].shift(7 * k) for k in (1, 2, 3, 4)], axis=1
    )
    daily["baseline"] = same_weekday.median(axis=1)
    daily["drop"] = 1 - daily["orders"] / daily["baseline"]
    anomalies = daily[daily["drop"] > drop_threshold].tail(10)

    lines = [f"🚨 異常偵測（訂單量較過去 4 週同星期中位數下降 > {drop_threshold*100:.0f}%）"]
    if anomalies.empty:
        lines.append("近期無異常日。")
    # 通路歸因：各通路當日訂單 vs 該通路過去 4 週同星期中位數
    channel_daily = (
        orders.groupby(["date", "channel"]).size().unstack(fill_value=0)
    )
    channel_baseline = pd.concat(
        [channel_daily.shift(7 * k) for k in (1, 2, 3, 4)]
    ).groupby(level=0).median()
    for _, row in anomalies.iterrows():
        drops = 1 - channel_daily.loc[row["date"]] / channel_baseline.loc[row["date"]]
        worst = drops.idxmax()
        lines.append(
            f"・{row['date'].strftime('%Y-%m-%d')}：訂單 {int(row['orders'])}"
            f"（基準 {row['baseline']:.0f}，下降 {row['drop']*100:.0f}%），"
            f"主要來自「{worst}」通路"
        )

    recent = daily.tail(60)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.plot(recent["date"], recent["orders"], label="每日訂單", lw=1.2)
    ax.plot(recent["date"], recent["baseline"], label="同星期基準", ls="--", lw=1)
    flagged = recent[recent["drop"] > drop_threshold]
    ax.scatter(flagged["date"], flagged["orders"], color="red", zorder=5, label="異常日")
    ax.set_title("近 60 日訂單量與異常標記")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.autofmt_xdate(rotation=30)
    chart = _save_chart(fig, "anomaly_detection.png", chart_dir)
    return Report("異常偵測", "\n".join(lines), chart)


# ---------------------------------------------------------------- 報表 4
def top_products(orders: pd.DataFrame, ad_spend: pd.DataFrame,
                 chart_dir: Path = CHART_DIR, top_n: int = 8) -> Report:
    """近 30 日商品排行：營收、銷量、退貨率。"""
    max_date = orders["date"].max()
    cur = orders[orders["date"] > max_date - pd.Timedelta(days=30)]
    grouped = (
        cur.groupby(["category", "product"])
        .agg(revenue=("net_revenue", "sum"), units=("quantity", "sum"),
             orders=("order_id", "count"), returns=("returned", "sum"))
        .reset_index()
        .sort_values("revenue", ascending=False)
        .head(top_n)
    )
    lines = [f"🏆 商品排行（近 30 日營收 Top {top_n}）"]
    for i, row in enumerate(grouped.itertuples(), 1):
        lines.append(
            f"{i}. {row.product}（{row.category}）：{_money(row.revenue)}，"
            f"銷量 {int(row.units)}，退貨率 {row.returns/row.orders*100:.1f}%"
        )

    fig, ax = plt.subplots(figsize=(8, 4))
    plot_data = grouped.sort_values("revenue")
    ax.barh(plot_data["product"], plot_data["revenue"] / 10000)
    ax.set_title(f"近 30 日商品營收 Top {top_n}（萬元）")
    ax.set_xlabel("NT$ 萬元")
    ax.grid(axis="x", alpha=0.3)
    chart = _save_chart(fig, "top_products.png", chart_dir)
    return Report("商品排行", "\n".join(lines), chart)


# ---------------------------------------------------------------- 報表 5
def weekly_trend(orders: pd.DataFrame, ad_spend: pd.DataFrame,
                 chart_dir: Path = CHART_DIR, weeks: int = 12) -> Report:
    """近 12 週趨勢：週營收、週訂單、週對週成長。"""
    weekly_all = (
        orders.set_index("date")
        .resample("W-MON", label="left", closed="left")
        .agg(orders=("order_id", "count"), revenue=("net_revenue", "sum"))
    )
    # 排除未走完的當週，避免「週成長 -44%」這種假警報
    max_date = orders["date"].max()
    complete = weekly_all[weekly_all.index + pd.Timedelta(days=6) <= max_date]
    weekly = complete.tail(weeks).copy()
    weekly["growth"] = weekly["revenue"].pct_change()
    lines = [f"📈 週趨勢（近 {weeks} 週）"]
    for date, row in weekly.tail(6).iterrows():
        growth = "—" if pd.isna(row["growth"]) else _pct(row["growth"])
        lines.append(
            f"・{date.strftime('%m/%d')} 週：營收 {_money(row['revenue'])}，"
            f"訂單 {int(row['orders']):,}，週成長 {growth}"
        )
    avg_growth = weekly["growth"].tail(4).mean()
    lines.append(f"近 4 週平均週成長：{_pct(avg_growth)}")

    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.bar(weekly.index.strftime("%m/%d"), weekly["revenue"] / 10000)
    ax.set_title(f"近 {weeks} 週淨營收（萬元）")
    ax.set_ylabel("NT$ 萬元")
    ax.grid(axis="y", alpha=0.3)
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    chart = _save_chart(fig, "weekly_trend.png", chart_dir)
    return Report("週趨勢", "\n".join(lines), chart)


# bot 按鈕與 CLI 共用的報表註冊表：key -> (按鈕文字, 函式)
REPORTS = {
    "daily": ("📊 每日摘要", daily_summary),
    "channel": ("🛒 通路表現", channel_performance),
    "anomaly": ("🚨 異常偵測", anomaly_detection),
    "top": ("🏆 商品排行", top_products),
    "weekly": ("📈 週趨勢", weekly_trend),
}
