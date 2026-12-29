import csv
import os
import time
from datetime import datetime
import pandas as pd
from binance.client import Client
from dotenv import load_dotenv
import threading
from flask import Flask

load_dotenv()

API_KEY = os.getenv("BINANCE_TESTNET_API_KEY")
API_SECRET = os.getenv("BINANCE_TESTNET_API_SECRET")

client = Client(API_KEY, API_SECRET, testnet=True)

# Strategy & Risk Parameters
SYMBOL = "BTCUSDT"
TRADE_QTY = 0.001
SHORT_WINDOW = 5
LONG_WINDOW = 15
STOP_LOSS_PCT = 0.02     # 2% stop-loss
TAKE_PROFIT_PCT = 0.04   # 4% take-profit
CSV_FILE = "trades.csv"


def init_csv():
    """Create trades.csv with headers if it doesn't exist."""
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, mode="w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["Timestamp", "Side", "Symbol", "Quantity", "Price", "OrderID", "Reason"])


def log_trade(side, price, order_id, reason):
    """Append an executed trade to trades.csv."""
    with open(CSV_FILE, mode="a", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            side,
            SYMBOL,
            TRADE_QTY,
            price,
            order_id,
            reason,
        ])


def get_klines():
    """Fetch recent 1-minute candlesticks and calculate SMAs."""
    klines = client.get_klines(symbol=SYMBOL, interval=Client.KLINE_INTERVAL_1MINUTE, limit=LONG_WINDOW + 5)
    df = pd.DataFrame(klines, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "number_of_trades",
        "taker_buy_base", "taker_buy_quote", "ignore"
    ])
    df["close"] = df["close"].astype(float)
    df["sma_short"] = df["close"].rolling(window=SHORT_WINDOW).mean()
    df["sma_long"] = df["close"].rolling(window=LONG_WINDOW).mean()
    return df


def run_bot():
    init_csv()
    in_position = False
    entry_price = None

    print(f"Starting paper-trading bot on {SYMBOL} (Testnet)...")
    print(f"Risk rules: Stop-Loss = -{STOP_LOSS_PCT*100:.0f}% | Take-Profit = +{TAKE_PROFIT_PCT*100:.0f}%")
    print(f"Logging trades to {CSV_FILE}. Press Ctrl+C to stop.\n")

    while True:
        try:
            df = get_klines()
            current_price = df["close"].iloc[-1]
            sma_short = df["sma_short"].iloc[-1]
            sma_long = df["sma_long"].iloc[-1]
            timestamp = datetime.now().strftime("%H:%M:%S")

            # Determine signal
            if sma_short > sma_long:
                signal = "BUY"
            elif sma_short < sma_long:
                signal = "SELL"
            else:
                signal = "HOLD"

            # Risk Management check if already holding BTC
            if in_position and entry_price is not None:
                pnl_pct = (current_price - entry_price) / entry_price
                status = f"In Position | Entry: ${entry_price:.2f} | PnL: {pnl_pct*100:+.2f}%"
                print(f"[{timestamp}] Price: ${current_price:.2f} | Signal: {signal} | {status}")

                # Check Stop-Loss (-2%)
                if pnl_pct <= -STOP_LOSS_PCT:
                    order = client.order_market_sell(symbol=SYMBOL, quantity=TRADE_QTY)
                    log_trade("SELL", current_price, order["orderId"], "STOP_LOSS")
                    print(f">>> STOP-LOSS triggered at ${current_price:.2f} ({pnl_pct*100:+.2f}%). Sold {TRADE_QTY} BTC.")
                    in_position = False
                    entry_price = None

                # Check Take-Profit (+4%)
                elif pnl_pct >= TAKE_PROFIT_PCT:
                    order = client.order_market_sell(symbol=SYMBOL, quantity=TRADE_QTY)
                    log_trade("SELL", current_price, order["orderId"], "TAKE_PROFIT")
                    print(f">>> TAKE-PROFIT triggered at ${current_price:.2f} ({pnl_pct*100:+.2f}%). Sold {TRADE_QTY} BTC.")
                    in_position = False
                    entry_price = None

                # Otherwise exit on bearish SMA crossover
                elif signal == "SELL":
                    order = client.order_market_sell(symbol=SYMBOL, quantity=TRADE_QTY)
                    log_trade("SELL", current_price, order["orderId"], "SMA_CROSSOVER")
                    print(f">>> SELL (SMA Crossover) executed at ${current_price:.2f} ({pnl_pct*100:+.2f}%).")
                    in_position = False
                    entry_price = None

            # Entry check if not currently in a position
            else:
                print(f"[{timestamp}] Price: ${current_price:.2f} | Signal: {signal} | No Position")
                if signal == "BUY":
                    order = client.order_market_buy(symbol=SYMBOL, quantity=TRADE_QTY)
                    entry_price = current_price
                    in_position = True
                    log_trade("BUY", current_price, order["orderId"], "SMA_CROSSOVER")
                    print(f">>> BUY executed at ${current_price:.2f} | SL: ${entry_price*(1-STOP_LOSS_PCT):.2f} | TP: ${entry_price*(1+TAKE_PROFIT_PCT):.2f}")

            time.sleep(60)

        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {e}")
            time.sleep(60)

app = Flask(__name__)

@app.route("/")
def health():
    return "Bot is alive!", 200

def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    threading.Thread(target=start_web_server, daemon=True).start()
    run_bot()