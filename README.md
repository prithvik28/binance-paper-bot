\# Binance Spot Testnet Paper-Trading Bot



A Python-based automated paper-trading bot built with `python-binance` and `pandas`. It fetches live `BTCUSDT` candlestick data, evaluates a Simple Moving Average (SMA) crossover strategy, places simulated market orders on the \*\*Binance Spot Testnet\*\*, and logs every executed trade to `trades.csv`.



> \*\*Disclaimer:\*\* This project runs strictly on the \*\*Binance Spot Testnet\*\* using virtual funds for educational and portfolio purposes. No real money is used.



\## Features

\- \*\*Live Market Data:\*\* Fetches 1-minute `BTCUSDT` klines via the Binance API.

\- \*\*SMA Crossover Strategy:\*\* Compares a 5-period short SMA against a 15-period long SMA to generate `BUY`, `SELL`, or `HOLD` signals.

\- \*\*Automated Trade Logging:\*\* Saves executed orders (`Timestamp`, `Side`, `Symbol`, `Quantity`, `Price`, `OrderID`) to `trades.csv`.

\- \*\*Secure Key Management:\*\* Uses `python-dotenv` and `.gitignore` to keep API credentials out of version control.



\## Tech Stack

\- Python 3

\- `python-binance`

\- `pandas`

\- `python-dotenv`



\## Setup \& Usage



1\. \*\*Clone the repository:\*\*

&#x20;  ```bash

&#x20;  git clone \[https://github.com/YOUR\_USERNAME/binance-paper-bot.git](https://github.com/YOUR\_USERNAME/binance-paper-bot.git)

&#x20;  cd binance-paper-bot

