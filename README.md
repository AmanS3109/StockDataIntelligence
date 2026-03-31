# Stock Data Intelligence Dashboard

> A production-ready, full-stack stock analytics platform featuring real-time data from Yahoo Finance, ML-powered price predictions, volatility scoring, and an interactive comparison dashboard.

![Python](https://img.shields.io/badge/Python-3.10+-3776ab?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Chart.js](https://img.shields.io/badge/Chart.js-4.x-ff6384?style=for-the-badge&logo=chartdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ed?style=for-the-badge&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)

---

## 📋 Table of Contents

- [Project Overview](#-project-overview)
- [Architecture](#-architecture)
- [Features](#-features)
- [Creativity Metrics](#-creativity-metrics-bonus)
- [Getting Started — Local (Virtual Env)](#-getting-started--local-virtual-env)
- [Getting Started — Docker](#-getting-started--docker)
- [API Documentation (Swagger)](#-api-documentation-swagger)
- [API Endpoints](#-api-endpoints)
- [Project Structure](#-project-structure)
- [Technology Stack](#-technology-stack)

---

## 🎯 Project Overview

This dashboard provides **end-to-end stock market intelligence** for 8 major companies across US and Indian markets. It automates the full data pipeline — from fetching raw market data to cleaning, enriching with custom analytics, generating ML predictions, and presenting everything through a beautiful, interactive web interface.

### What It Does

1. **Fetches** 2 years of daily OHLCV data from Yahoo Finance for AAPL, MSFT, GOOGL, AMZN, TSLA, META, INFY.NS, and TCS.NS.
2. **Cleans** the data: forward-fills gaps, standardizes date formats to `YYYY-MM-DD`.
3. **Enriches** each record with computed metrics: daily returns, 7-day moving averages, 52-week highs/lows.
4. **Scores** each stock with a volatility index and mock sentiment multiplier.
5. **Predicts** the next 3 trading days of closing prices using Linear Regression.
6. **Stores** everything in a portable SQLite database.
7. **Serves** a REST API (FastAPI) with built-in Swagger documentation.
8. **Visualizes** data through a glassmorphism-styled dashboard with Chart.js.

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Browser (Frontend)                    │
│  ┌───────────┐  ┌──────────────┐  ┌──────────────────┐ │
│  │  Sidebar   │  │  Chart.js    │  │  Data Table      │ │
│  │  (Company  │  │  (Line/MA/   │  │  (Scrollable,    │ │
│  │   List)    │  │   Predict)   │  │   Color-coded)   │ │
│  └───────────┘  └──────────────┘  └──────────────────┘ │
└───────────────────────┬─────────────────────────────────┘
                        │ HTTP (REST API)
┌───────────────────────▼─────────────────────────────────┐
│                 FastAPI Backend (main.py)                │
│  GET /companies │ GET /data/{sym} │ GET /summary/{sym}  │
│  GET /compare   │ POST /refresh   │ Static File Server  │
│                 │ LRU Cache Layer │                      │
└───────────────────────┬─────────────────────────────────┘
                        │ SQLAlchemy
┌───────────────────────▼─────────────────────────────────┐
│              SQLite Database (stock_data.db)             │
│  ┌──────────────┐  ┌────────────────────────────────┐   │
│  │  companies   │  │         stock_data              │   │
│  │  (symbol,    │  │  (date, symbol, OHLCV,         │   │
│  │   name)      │  │   daily_return, ma_7, 52w,     │   │
│  └──────────────┘  │   volatility, sentiment, pred) │   │
│                    └────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
                        ▲
┌───────────────────────┴─────────────────────────────────┐
│            Data Pipeline (data_engine.py)                │
│  yfinance → Clean → Metrics → Volatility → Sentiment   │
│           → ML Predict (sklearn) → SQLite               │
└─────────────────────────────────────────────────────────┘
```

---

## ✨ Features

| Feature | Description |
|---|---|
| 📈 **Real-Time Data** | 2 years of daily OHLCV data fetched from Yahoo Finance |
| 🧹 **Data Cleaning** | Forward-fill gaps, standardized date formats |
| 📊 **Technical Metrics** | Daily returns, 7-day MA, 52-week high/low |
| 🎯 **Volatility Score** | 20-day rolling σ of daily returns |
| 🧠 **ML Predictions** | 3-day closing price forecast (Linear Regression) |
| 💡 **Sentiment Multiplier** | Simulated market mood indicator (0.8–1.2) |
| ⚡ **LRU Caching** | API responses cached per (symbol, date) for performance |
| ⚖️ **Stock Comparison** | Overlay two stocks' prices and returns on one chart |
| 📄 **Swagger Docs** | Auto-generated interactive API docs at `/docs` |
| 🐳 **Docker Ready** | One-command deployment via `docker-compose` |

---

## 🧪 Creativity Metrics (Bonus)

### Volatility Score

The **Volatility Score** is the **20-day rolling standard deviation of daily returns**. It quantifies how wildly a stock's price swings over a ~1 month trading window.

```
Volatility = σ(daily_return[t-19 : t])
```

- **Low volatility** (< 1.5%) → Stable, low-risk asset
- **High volatility** (> 2.5%) → Risky, speculative movements

The sidebar shows a **"HIGH VOL"** or **"STABLE"** badge for quick visual triage.

### Mock Sentiment Multiplier

A simulated metric ranging from **0.8 to 1.2** that represents market sentiment:

- `< 1.0` → Bearish sentiment (fear)
- `= 1.0` → Neutral
- `> 1.0` → Bullish sentiment (greed)

In production, this would be powered by NLP analysis of news headlines, Twitter, and Reddit sentiment. Here it's seeded deterministically per date for reproducibility.

### ML Price Predictions

A **Scikit-Learn Linear Regression** model trained on each stock's full historical closing prices to predict the **next 3 trading days**:

- **Feature**: Ordinal day index (0, 1, 2, …, N)
- **Target**: Daily closing price
- **Output**: 3 future price points, displayed on the chart as a **dotted purple line**

This is intentionally simple to demonstrate the ML integration pattern. Production alternatives: ARIMA, LSTM, Facebook Prophet.

---

## 🚀 Getting Started — Local (Virtual Env)

### Prerequisites

- Python 3.10 or higher
- pip (Python package manager)

### Steps

```bash
# 1. Clone / navigate to the project
cd StockDataIntelligence

# 2. Create a virtual environment
python -m venv venv

# 3. Activate it
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 4. Install dependencies
pip install -r requirements.txt

# 5. (Optional) Bootstrap the database manually
python data_engine.py

# 6. Start the server
python main.py
# OR
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

> **Note**: If you skip step 5, the server will automatically run the data pipeline on first launch. This may take 1-2 minutes while it fetches data from Yahoo Finance.

### Access the Dashboard

| Resource | URL |
|---|---|
| 🖥 Dashboard | [http://localhost:8000/](http://localhost:8000/) |
| 📄 Swagger Docs | [http://localhost:8000/docs](http://localhost:8000/docs) |
| 📘 ReDoc | [http://localhost:8000/redoc](http://localhost:8000/redoc) |

---

## 🐳 Getting Started — Docker

### Prerequisites

- Docker Engine 20+
- Docker Compose v2+

### Steps

```bash
# 1. Build and run (foreground)
docker-compose up --build

# OR run in the background
docker-compose up --build -d

# 2. Stop the service
docker-compose down
```

The SQLite database is persisted in a Docker volume, so your data survives container restarts.

---

## 📄 API Documentation (Swagger)

FastAPI automatically generates interactive API documentation. Once the server is running, visit:

- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/companies` | List all tracked stock symbols and company names |
| `GET` | `/data/{symbol}` | Last 30 days of data + volatility + ML predictions |
| `GET` | `/summary/{symbol}` | 52-week high/low, avg close, current volatility |
| `GET` | `/compare?symbol1=X&symbol2=Y` | Merged closing prices & daily returns for comparison |
| `POST` | `/refresh` | Re-run the data pipeline with fresh market data |

### Example Requests

```bash
# Get all companies
curl http://localhost:8000/companies

# Get AAPL data
curl http://localhost:8000/data/AAPL

# Get MSFT summary
curl http://localhost:8000/summary/MSFT

# Compare two stocks
curl "http://localhost:8000/compare?symbol1=AAPL&symbol2=GOOGL"
```

---

## 📁 Project Structure

```
StockDataIntelligence/
├── main.py                 # FastAPI server — API endpoints & static serving
├── data_engine.py          # ETL pipeline — fetch, clean, enrich, predict, store
├── requirements.txt        # Pinned Python dependencies
├── Dockerfile              # Container image definition
├── docker-compose.yml      # One-click deployment orchestration
├── README.md               # This file
├── stock_data.db           # SQLite database (auto-generated)
└── static/
    ├── index.html          # Dashboard UI — single-page app
    ├── style.css           # Design system — dark theme, glassmorphism
    └── app.js              # Frontend logic — Chart.js, API calls, state
```

---

## 🛠 Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend** | FastAPI 0.115 | Async REST API with auto-generated Swagger docs |
| **Server** | Uvicorn | ASGI server for production-grade performance |
| **Database** | SQLite + SQLAlchemy | Portable, zero-config relational storage |
| **Data Fetch** | yfinance | Yahoo Finance API wrapper for OHLCV data |
| **Data Processing** | Pandas, NumPy | DataFrame operations, numerical computing |
| **Machine Learning** | Scikit-Learn | Linear Regression for price prediction |
| **Frontend** | HTML, CSS, JavaScript | Vanilla stack — no framework bloat |
| **Charts** | Chart.js 4.x | Interactive, responsive data visualization |
| **Containerization** | Docker, Docker Compose | Reproducible deployment |
| **Caching** | functools.lru_cache | In-memory response caching per (symbol, date) |

---

## 📜 License

This project is built for educational and internship assessment purposes.

---

<p align="center">
  Built with ❤️ using Python, FastAPI, and Chart.js
</p>
