import csv
import os
import time
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv
from binance.client import Client
from binance.exceptions import BinanceAPIException

# 1. Load secret keys from .env
load_dotenv()
API_KEY = os.getenv("BINANCE_TESTNET_API_KEY")
API_SECRET = os.getenv("BINANCE_TESTNET_API_SECRET")

# 2. Connect to Binance Spot Testnet (fake money)
client = Client(API_KEY, API_SECRET, testnet=True)

SYMBOL = "BTCUSDT"
INTERVAL = Client.KLINE_INTERVAL_1MINUTE
SHORT_WINDOW = 5
LONG_WINDOW = 15
TRADE_QUANTITY = 0.001  # Fake BTC amount per trade
LOG_FILE = "trades.csv"

def init_csv():
    """Create trades.csv with column headers if it doesn't exist yet."""
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, mode="w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["Timestamp", "Side", "Symbol", "Quantity", "Price", "OrderID"])

def log_trade(side, symbol, quantity, price, order_id):
    """Append a single executed trade as a new row in trades.csv."""
    with open(LOG_FILE, mode="a", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            side,
            symbol,
            quantity,
            f"{price:.2f}",
            order_id
        ])

def get_klines(symbol, interval, limit=50):
    """Fetch recent candlestick data as a Pandas DataFrame."""
    klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
    df = pd.DataFrame(klines, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "number_of_trades",
        "taker_buy_base", "taker_buy_quote", "ignore"
    ])
    df["close"] = df["close"].astype(float)
    return df

def check_signal(df):
    """Simple Moving Average (SMA) Crossover Strategy."""
    df["sma_short"] = df["close"].rolling(window=SHORT_WINDOW).mean()
    df["sma_long"] = df["close"].rolling(window=LONG_WINDOW).mean()

    prev_short, curr_short = df["sma_short"].iloc[-2], df["sma_short"].iloc[-1]
    prev_long, curr_long = df["sma_long"].iloc[-2], df["sma_long"].iloc[-1]

    if prev_short <= prev_long and curr_short > curr_long:
        return "BUY"
    elif prev_short >= prev_long and curr_short < curr_long:
        return "SELL"
    return "HOLD"

def place_order(side, symbol, quantity, current_price):
    """Place a simulated Market Order and save it to trades.csv."""
    try:
        order = client.create_order(
            symbol=symbol,
            side=side,
            type=Client.ORDER_TYPE_MARKET,
            quantity=quantity
        )
        order_id = order["orderId"]
        log_trade(side, symbol, quantity, current_price, order_id)
        print(f"[{time.strftime('%H:%M:%S')}] {side} EXECUTED & LOGGED | ID: {order_id} | Price: ${current_price:.2f}")
    except BinanceAPIException as e:
        print(f"API Error: {e}")

def run_bot():
    init_csv()
    print(f"Starting paper-trading bot on {SYMBOL} (Testnet)...")
    print(f"Logging trades to {LOG_FILE}. Press Ctrl+C to stop.\n")
    while True:
        try:
            df = get_klines(SYMBOL, INTERVAL)
            signal = check_signal(df)
            current_price = df["close"].iloc[-1]
            print(f"[{time.strftime('%H:%M:%S')}] Price: ${current_price:.2f} | Signal: {signal}")

            if signal == "BUY":
                place_order(Client.SIDE_BUY, SYMBOL, TRADE_QUANTITY, current_price)
            elif signal == "SELL":
                place_order(Client.SIDE_SELL, SYMBOL, TRADE_QUANTITY, current_price)

            time.sleep(60)
        except Exception as e:
            print(f"Unexpected error: {e}")
            time.sleep(10)

if __name__ == "__main__":
    run_bot()