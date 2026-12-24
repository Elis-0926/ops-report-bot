"""Telegram bot：用 Inline Keyboard 按鈕輸出營運報表。

用法：
    export TELEGRAM_BOT_TOKEN="<向 @BotFather 申請的 token>"
    python3 bot.py

沒有 token 時會印出說明並結束（不會噴 traceback）。
報表邏輯全部在 reports.py，bot 只負責介面：按鈕 -> 呼叫函式 -> 回傳文字與圖表。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from reports import REPORTS, load_data

try:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
    from telegram.ext import (
        Application,
        CallbackQueryHandler,
        CommandHandler,
        ContextTypes,
    )
except ImportError:  # 尚未安裝 python-telegram-bot
    InlineKeyboardButton = None  # type: ignore[assignment]


def _keyboard() -> "InlineKeyboardMarkup":
    buttons = [
        [InlineKeyboardButton(label, callback_data=key)]
        for key, (label, _fn) in REPORTS.items()
    ]
    return InlineKeyboardMarkup(buttons)


async def start(update: "Update", _context: "ContextTypes.DEFAULT_TYPE") -> None:
    await update.message.reply_text(
        "營運報表小幫手 📋\n點下面的按鈕，我就把報表送過來：",
        reply_markup=_keyboard(),
    )


async def on_button(update: "Update", _context: "ContextTypes.DEFAULT_TYPE") -> None:
    query = update.callback_query
    await query.answer()
    _label, fn = REPORTS[query.data]
    orders, ad_spend = load_data()
    report = fn(orders, ad_spend)
    if report.chart_path and Path(report.chart_path).exists():
        with open(report.chart_path, "rb") as photo:
            await query.message.reply_photo(photo=photo, caption=report.text)
    else:
        await query.message.reply_text(report.text)
    await query.message.reply_text("還想看哪一份？", reply_markup=_keyboard())


def main() -> int:
    if InlineKeyboardButton is None:
        print("尚未安裝 python-telegram-bot，請先執行：pip install -r requirements.txt")
        return 1
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print(
            "找不到 TELEGRAM_BOT_TOKEN 環境變數。\n"
            "1. 在 Telegram 找 @BotFather，用 /newbot 建立 bot 取得 token\n"
            "2. export TELEGRAM_BOT_TOKEN=\"<你的 token>\"\n"
            "3. 再執行 python3 bot.py\n"
            "（沒有 token 也沒關係：python3 demo.py 可以在本機直接跑全部報表）"
        )
        return 1

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(on_button))
    print("Bot 啟動中… 在 Telegram 對你的 bot 傳 /start 試試（Ctrl+C 結束）")
    app.run_polling()
    return 0


if __name__ == "__main__":
    sys.exit(main())
