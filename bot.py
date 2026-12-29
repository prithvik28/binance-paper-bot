import os
import csv
import json
import time
import threading
from datetime import datetime

import pandas as pd
import requests
import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv
from flask import Flask
from binance.client import Client
from binance.exceptions import BinanceAPIException

load_dotenv()

API_KEY = os.getenv("BINANCE_TESTNET_API_KEY")
API_SECRET = os.getenv("BINANCE_TESTNET_API_SECRET")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = str(os.getenv("TELEGRAM_CHAT_ID", ""))

GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
GOOGLE_CREDS_JSON = os.getenv("GOOGLE_CREDS_JSON")

# Strategy & Risk Parameters
SYMBOL = "BTCUSDT"
INTERVAL = Client.KLINE_INTERVAL_1MINUTE
SHORT_WINDOW = 5
LONG_WINDOW = 15
TRADE_QUANTITY = 0.001
STOP_LOSS_PCT = 0.02    # -2%
TAKE_PROFIT_PCT = 0.04  # +4%
CHECK_INTERVAL_SEC = 60
CSV_FILE = "trades.csv"

# Shared state for /status command
START_TIME = datetime.now()
bot_state = {
    "price": 0.0,
    "in_position": False,
    "entry_price": 0.0,
    "signal": "N/A",
    "trades_count": 0,
    "last_update": "Starting...",
}
state_lock = threading.Lock()

# Flask keep-alive server
app = Flask(__name__)


@app.route("/")
def health():
    return "Bot is alive!", 200


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


def send_telegram(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown",
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Telegram alert failed: {e}")


def format_status_message():
    with state_lock:
        price = bot_state["price"]
        in_pos = bot_state["in_position"]
        entry = bot_state["entry_price"]
        signal = bot_state["signal"]
        trades = bot_state["trades_count"]
        last_upd = bot_state["last_update"]

    uptime = str(datetime.now() - START_TIME).split(".")[0]
    if in_pos and entry > 0:
        pnl_pct = (price - entry) / entry * 100
        pnl_usd = (price - entry) * TRADE_QUANTITY
        sl = entry * (1 - STOP_LOSS_PCT)
        tp = entry * (1 + TAKE_PROFIT_PCT)
        pos_text = (
            f"🟢 *In Position*\n"
            f"• Entry: `${entry:,.2f}`\n"
            f"• Unrealized PnL: `${pnl_usd:+.2f}` (`{pnl_pct:+.2f}%`)\n"
            f"• SL: `${sl:,.2f}` | TP: `${tp:,.2f}`"
        )
    else:
        pos_text = "⚪ *No Open Position* (waiting for BUY signal)"

    return (
        f"📊 *Bot Status — {SYMBOL}*\n"
        f"• Price: `${price:,.2f}`\n"
        f"• Signal: `{signal}`\n"
        f"{pos_text}\n"
        f"• Trades this session: `{trades}`\n"
        f"• Uptime: `{uptime}`\n"
        f"• Last check: `{last_upd}`"
    )


def telegram_command_listener():
    """Poll Telegram getUpdates to answer /status commands."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return

    offset = 0
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"

    while True:
        try:
            resp = requests.get(
                url,
                params={"offset": offset, "timeout": 20},
                timeout=25,
            )
            data = resp.json()
            if data.get("ok"):
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    msg = update.get("message", {})
                    chat_id = str(msg.get("chat", {}).get("id", ""))
                    text = msg.get("text", "").strip().lower()

                    if chat_id == TELEGRAM_CHAT_ID and text == "/status":
                        send_telegram(format_status_message())
        except Exception as e:
            print(f"Telegram listener error: {e}")
            time.sleep(5)


def get_gsheet():
    """Connect to Google Sheets if credentials are configured."""
    if not GOOGLE_SHEET_ID or not GOOGLE_CREDS_JSON:
        return None
    try:
        creds_dict = json.loads(GOOGLE_CREDS_JSON)
        scopes = ["https://www.googleapis.com/auth/spreadsheets"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        gc = gspread.authorize(creds)
        return gc.open_by_key(GOOGLE_SHEET_ID).sheet1
    except Exception as e:
        print(f"Google Sheets connection failed: {e}")
        return None


def init_csv():
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, mode="w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["Timestamp", "Side", "Symbol", "Quantity", "Price", "OrderID", "Reason"]
            )


def log_trade(sheet, side, symbol, qty, price, order_id, reason):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    row = [timestamp, side, symbol, qty, f"{price:.2f}", str(order_id), reason]

    # Always write local CSV backup
    with open(CSV_FILE, mode="a", newline="") as f:
        csv.writer(f).writerow(row)

    # Persist permanently to Google Sheets
    if sheet:
        try:
            sheet.append_row(row)
        except Exception as e:
            print(f"Google Sheets append failed: {e}")
            send_telegram(f"⚠️ *Sheet logging failed:* `{e}`")


def get_klines(client, symbol, interval, limit=50):
    klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
    df = pd.DataFrame(
        klines,
        columns=[
            "open_time", "open", "high", "low", "close", "volume",
            "close_time", "quote_asset_volume", "number_of_trades",
            "taker_buy_base_vol", "taker_buy_quote_vol", "ignore",
        ],
    )
    df["close"] = df["close"].astype(float)
    df["sma_short"] = df["close"].rolling(window=SHORT_WINDOW).mean()
    df["sma_long"] = df["close"].rolling(window=LONG_WINDOW).mean()
    return df


def run_bot():
    if not API_KEY or not API_SECRET:
        print("Error: BINANCE_TESTNET_API_KEY or BINANCE_TESTNET_API_SECRET not set.")
        return

    client = Client(API_KEY, API_SECRET, testnet=True)
    init_csv()
    sheet = get_gsheet()
    sheet_status = "Connected" if sheet else "Disabled (CSV only)"

    in_position = False
    entry_price = 0.0

    print(f"Starting paper-trading bot on {SYMBOL} (Testnet) | Sheets: {sheet_status}")
    send_telegram(
        f"🚀 *Binance Paper Bot started* on `{SYMBOL}` Testnet\n"
        f"• SL: `-2%` | TP: `+4%`\n"
        f"• Google Sheets: `{sheet_status}`\n"
        f"• Send `/status` anytime for a live snapshot."
    )

    while True:
        try:
            df = get_klines(client, SYMBOL, INTERVAL, limit=max(LONG_WINDOW + 10, 50))
            latest = df.iloc[-1]
            current_price = latest["close"]
            sma_short = latest["sma_short"]
            sma_long = latest["sma_long"]

            if pd.isna(sma_short) or pd.isna(sma_long):
                time.sleep(CHECK_INTERVAL_SEC)
                continue

            signal = "BUY" if sma_short > sma_long else "SELL"
            now_str = datetime.now().strftime("%H:%M:%S")

            with state_lock:
                bot_state["price"] = current_price
                bot_state["signal"] = signal
                bot_state["in_position"] = in_position
                bot_state["entry_price"] = entry_price
                bot_state["last_update"] = now_str

            if in_position:
                pnl_pct = (current_price - entry_price) / entry_price
                sl_price = entry_price * (1 - STOP_LOSS_PCT)
                tp_price = entry_price * (1 + TAKE_PROFIT_PCT)
                print(
                    f"[{now_str}] Price: ${current_price:.2f} | Signal: {signal} | "
                    f"In Position (Entry: ${entry_price:.2f}, PnL: {pnl_pct*100:+.2f}%)"
                )

                exit_reason = None
                if pnl_pct <= -STOP_LOSS_PCT:
                    exit_reason = "STOP_LOSS"
                elif pnl_pct >= TAKE_PROFIT_PCT:
                    exit_reason = "TAKE_PROFIT"
                elif signal == "SELL":
                    exit_reason = "SMA_CROSSOVER"

                if exit_reason:
                    order = client.create_order(
                        symbol=SYMBOL,
                        side=Client.SIDE_SELL,
                        type=Client.ORDER_TYPE_MARKET,
                        quantity=TRADE_QUANTITY,
                    )
                    order_id = order.get("orderId", "N/A")
                    log_trade(sheet, "SELL", SYMBOL, TRADE_QUANTITY, current_price, order_id, exit_reason)

                    if exit_reason == "STOP_LOSS":
                        send_telegram(f"🔴 *STOP-LOSS {SYMBOL}*\nExit: ${current_price:.2f} ({pnl_pct*100:+.2f}%)")
                    elif exit_reason == "TAKE_PROFIT":
                        send_telegram(f"💰 *TAKE-PROFIT {SYMBOL}*\nExit: ${current_price:.2f} ({pnl_pct*100:+.2f}%)")
                    else:
                        send_telegram(f"🟡 *SELL (SMA) {SYMBOL}*\nExit: ${current_price:.2f} ({pnl_pct*100:+.2f}%)")

                    in_position = False
                    entry_price = 0.0
                    with state_lock:
                        bot_state["in_position"] = False
                        bot_state["entry_price"] = 0.0
                        bot_state["trades_count"] += 1
            else:
                print(f"[{now_str}] Price: ${current_price:.2f} | Signal: {signal} | No Position")
                if signal == "BUY":
                    order = client.create_order(
                        symbol=SYMBOL,
                        side=Client.SIDE_BUY,
                        type=Client.ORDER_TYPE_MARKET,
                        quantity=TRADE_QUANTITY,
                    )
                    order_id = order.get("orderId", "N/A")
                    entry_price = current_price
                    in_position = True
                    sl_price = entry_price * (1 - STOP_LOSS_PCT)
                    tp_price = entry_price * (1 + TAKE_PROFIT_PCT)
                    log_trade(sheet, "BUY", SYMBOL, TRADE_QUANTITY, current_price, order_id, "SMA_CROSSOVER")
                    send_telegram(
                        f"🟢 *BUY {SYMBOL}*\nPrice: ${current_price:.2f}\nSL: ${sl_price:.2f}\nTP: ${tp_price:.2f}"
                    )
                    with state_lock:
                        bot_state["in_position"] = True
                        bot_state["entry_price"] = entry_price
                        bot_state["trades_count"] += 1

        except BinanceAPIException as e:
            print(f"Binance API error: {e}")
            send_telegram(f"⚠️ *Binance API Error:* `{e}`")
        except Exception as e:
            print(f"Error: {e}")
            send_telegram(f"⚠️ *Bot Error:* `{e}`")

        time.sleep(CHECK_INTERVAL_SEC)


if __name__ == "__main__":
    threading.Thread(target=start_web_server, daemon=True).start()
    threading.Thread(target=telegram_command_listener, daemon=True).start()
    run_bot()