import os
import csv
import time
import threading
from datetime import datetime

import pandas as pd
import requests
from dotenv import load_dotenv
from flask import Flask
from binance.client import Client
from binance.exceptions import BinanceAPIException

# Load environment variables from .env (local) or Render Environment
load_dotenv()

API_KEY = os.getenv("BINANCE_TESTNET_API_KEY")
API_SECRET = os.getenv("BINANCE_TESTNET_API_SECRET")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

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

# Flask keep-alive server for Render + UptimeRobot
app = Flask(__name__)


@app.route("/")
def health():
    return "Bot is alive!", 200


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


def send_telegram(message):
    """Send a push notification to Telegram if credentials are configured."""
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


def init_csv():
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, mode="w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["Timestamp", "Side", "Symbol", "Quantity", "Price", "OrderID", "Reason"]
            )


def log_trade(side, symbol, qty, price, order_id, reason):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(CSV_FILE, mode="a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([timestamp, side, symbol, qty, f"{price:.2f}", order_id, reason])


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

    in_position = False
    entry_price = 0.0

    print(f"Starting paper-trading bot on {SYMBOL} (Testnet)...")
    print(f"Risk rules: Stop-Loss = -{int(STOP_LOSS_PCT*100)}% | Take-Profit = +{int(TAKE_PROFIT_PCT*100)}%")
    print(f"Logging trades to {CSV_FILE}. Press Ctrl+C to stop.")
    send_telegram(f"🚀 *Binance Paper Bot started* on `{SYMBOL}` Testnet (SL: -2% | TP: +4%)")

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

            if in_position:
                pnl_pct = (current_price - entry_price) / entry_price
                sl_price = entry_price * (1 - STOP_LOSS_PCT)
                tp_price = entry_price * (1 + TAKE_PROFIT_PCT)
                print(
                    f"[{now_str}] Price: ${current_price:.2f} | Signal: {signal} | "
                    f"In Position (Entry: ${entry_price:.2f}, PnL: {pnl_pct*100:+.2f}%) | "
                    f"SL: ${sl_price:.2f} | TP: ${tp_price:.2f}"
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
                    log_trade("SELL", SYMBOL, TRADE_QUANTITY, current_price, order_id, exit_reason)
                    print(f">>> SELL ({exit_reason}) executed at ${current_price:.2f} ({pnl_pct*100:+.2f}%)")

                    if exit_reason == "STOP_LOSS":
                        send_telegram(f"🔴 *STOP-LOSS {SYMBOL}*\nExit: ${current_price:.2f} ({pnl_pct*100:+.2f}%)")
                    elif exit_reason == "TAKE_PROFIT":
                        send_telegram(f"💰 *TAKE-PROFIT {SYMBOL}*\nExit: ${current_price:.2f} ({pnl_pct*100:+.2f}%)")
                    else:
                        send_telegram(f"🟡 *SELL (SMA) {SYMBOL}*\nExit: ${current_price:.2f} ({pnl_pct*100:+.2f}%)")

                    in_position = False
                    entry_price = 0.0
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
                    log_trade("BUY", SYMBOL, TRADE_QUANTITY, current_price, order_id, "SMA_CROSSOVER")
                    print(f">>> BUY executed at ${current_price:.2f} | SL: ${sl_price:.2f} | TP: ${tp_price:.2f}")
                    send_telegram(
                        f"🟢 *BUY {SYMBOL}*\nPrice: ${current_price:.2f}\nSL: ${sl_price:.2f}\nTP: ${tp_price:.2f}"
                    )

        except BinanceAPIException as e:
            print(f"Binance API error: {e}")
            send_telegram(f"⚠️ *Binance API Error:* `{e}`")
        except Exception as e:
            print(f"Error: {e}")
            send_telegram(f"⚠️ *Bot Error:* `{e}`")

        time.sleep(CHECK_INTERVAL_SEC)


if __name__ == "__main__":
    threading.Thread(target=start_web_server, daemon=True).start()
    run_bot()