# Binance Spot Testnet Paper-Trading Bot

A Python-based automated cryptocurrency paper-trading bot that executes simulated trades on the **Binance Spot Testnet** using a Simple Moving Average (SMA) crossover strategy with built-in risk management. Hosted 24/7 in the cloud on **Render** with a Flask keep-alive endpoint and **UptimeRobot** monitoring.

* **Live Health Endpoint:** https://binance-paper-bot-z781.onrender.com
* **GitHub Repository:** https://github.com/prithvik28/binance-paper-bot

---

## Features
* **SMA Crossover Strategy:** Monitors 1-minute `BTCUSDT` candlesticks using a **5-period short SMA** and **15-period long SMA** computed with `pandas`.
* **Automated Risk Management:**
  * **Stop-Loss:** Automatically exits a position if price drops **2%** below entry price.
  * **Take-Profit:** Automatically locks in gains if price rises **4%** above entry price.
* **Trade Logging:** Records every simulated trade in `trades.csv` with `Timestamp`, `Side`, `Symbol`, `Quantity`, `Price`, `OrderID`, and exit `Reason` (`SMA_CROSSOVER`, `STOP_LOSS`, or `TAKE_PROFIT`).
* **24/7 Free Cloud Hosting:** Includes a lightweight **Flask** health server running on a background thread so **UptimeRobot** can ping the service every 5 minutes and prevent Render's free tier from spinning down.
* **API Key Security:** Uses `python-dotenv` and `.gitignore` to keep Testnet credentials out of source control.

---

## Tech Stack
* **Language:** Python 3.x
* **Libraries:** `python-binance`, `pandas`, `python-dotenv`, `flask`
* **Deployment:** Render (Free Web Service) + UptimeRobot
* **Version Control:** Git & GitHub

---

## Project Structure
* `bot.py` — Main trading loop, SMA calculation, Stop-Loss/Take-Profit checks, and Flask keep-alive server.
* `requirements.txt` — Python dependencies for local setup and Render deployment.
* `trades.csv` — Local log of simulated trades and exit reasons.
* `.gitignore` — Prevents `.env` and virtual environment files from being committed.

---

## Local Setup & Usage

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/prithvik28/binance-paper-bot.git](https://github.com/prithvik28/binance-paper-bot.git)
   cd binance-paper-bot