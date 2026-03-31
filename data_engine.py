"""
data_engine.py — Stock Data Intelligence Pipeline
===================================================
This module is the heart of our data infrastructure. It handles:
  1. Fetching raw OHLCV data from Yahoo Finance via `yfinance`
  2. Cleaning & normalizing: forward-fill gaps, standardize dates
  3. Feature engineering: daily returns, moving averages, 52-week extremes
  4. Creativity metrics: volatility score, mock sentiment multiplier
  5. ML predictions: 3-day closing-price forecast via Linear Regression
  6. Persistence: everything lands in a local SQLite database

Run this file directly (`python data_engine.py`) to bootstrap the database
before starting the FastAPI server.
"""

import random
import datetime as dt

import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.linear_model import LinearRegression
from sqlalchemy import create_engine, text

# ─── Configuration ────────────────────────────────────────────────────────────

# Tracked companies — a mix of US mega-caps and Indian blue-chips
# to demonstrate cross-market coverage.
COMPANIES = {
    "AAPL":    "Apple Inc.",
    "MSFT":    "Microsoft Corporation",
    "GOOGL":   "Alphabet Inc.",
    "AMZN":    "Amazon.com Inc.",
    "TSLA":    "Tesla Inc.",
    "INFY.NS": "Infosys Limited",
    "TCS.NS":  "Tata Consultancy Services",
    "META":    "Meta Platforms Inc.",
}

DATABASE_URL = "sqlite:///stock_data.db"
LOOKBACK_YEARS = 2  # How far back to fetch historical data
PREDICTION_DAYS = 3  # How many days ahead the ML model forecasts


# ─── 1. Data Fetching ────────────────────────────────────────────────────────

def fetch_stock_data(symbol: str, years: int = LOOKBACK_YEARS) -> pd.DataFrame:
    """
    Pull daily OHLCV data from Yahoo Finance.

    Why `yfinance`?  It's the de-facto open-source wrapper around Yahoo's
    (unofficial) API.  We request `{years}y` of data so our 52-week
    calculations always have enough history even if there are missing
    trading days.
    """
    end_date = dt.date.today()
    start_date = end_date - dt.timedelta(days=years * 365)

    print(f"  ⬇  Fetching {symbol} from {start_date} to {end_date} ...")
    ticker = yf.Ticker(symbol)
    df = ticker.history(start=str(start_date), end=str(end_date))

    if df.empty:
        print(f"  ⚠  No data returned for {symbol}. Skipping.")
        return pd.DataFrame()

    # yfinance returns a DatetimeIndex — flatten it to a column so it
    # survives the SQLite round-trip cleanly.
    df.index = df.index.tz_localize(None)
    df.reset_index(inplace=True)
    df.rename(columns={"Date": "date"}, inplace=True)
    df["symbol"] = symbol

    return df


# ─── 2. Data Cleaning ────────────────────────────────────────────────────────

def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize the raw DataFrame:
      • Forward-fill any NaN values that arise from trading holidays /
        data gaps — this prevents downstream calculations from exploding.
      • Standardize the date column to YYYY-MM-DD strings.
      • Keep only the columns we actually need.
    """
    if df.empty:
        return df

    # Select and rename to lowercase for consistency across the pipeline
    cols_needed = ["date", "symbol", "Open", "High", "Low", "Close", "Volume"]
    df = df[[c for c in cols_needed if c in df.columns]].copy()
    df.columns = [c.lower() for c in df.columns]

    # Forward-fill then back-fill as a safety net so *no* NaNs remain
    df.ffill(inplace=True)
    df.bfill(inplace=True)

    # Ensure date is a clean string — SQLite stores TEXT, and we want
    # deterministic formatting everywhere.
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")

    return df


# ─── 3. Feature Engineering ──────────────────────────────────────────────────

def add_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """
    Derive the analytical columns that power our dashboard:

    • daily_return       — intra-day percentage move (Close-Open)/Open.
                           This is more intuitive for users than log-returns.
    • ma_7               — 7-day simple moving average of Close.
                           Smooths noise and highlights short-term trend.
    • high_52w / low_52w — Rolling 252-trading-day extremes.
                           252 ≈ 1 year of trading days on most exchanges.
    """
    if df.empty:
        return df

    # Daily return as a fraction (0.02 = +2 %).
    # Guard against division-by-zero on $0 opens (shouldn't happen, but safety first).
    df["daily_return"] = np.where(
        df["open"] != 0,
        (df["close"] - df["open"]) / df["open"],
        0.0,
    )

    # Simple Moving Average — 7-day window, min_periods=1 so early rows
    # still get a value rather than NaN.
    df["ma_7"] = df["close"].rolling(window=7, min_periods=1).mean()

    # 52-week high / low — 252 trading days ≈ 1 calendar year
    df["high_52w"] = df["high"].rolling(window=252, min_periods=1).max()
    df["low_52w"] = df["low"].rolling(window=252, min_periods=1).min()

    return df


# ─── 4. Creativity Metrics ───────────────────────────────────────────────────

def add_volatility_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Volatility Score: 20-day rolling standard deviation of daily returns.

    Why 20 days?  It roughly maps to 1 trading month, the standard
    window used by options traders (Cboe VIX uses ~30 calendar days).
    A higher score → more uncertain / risky asset over that window.
    """
    if df.empty:
        return df

    df["volatility_score"] = (
        df["daily_return"]
        .rolling(window=20, min_periods=1)
        .std()
    )
    return df


def add_sentiment_multiplier(df: pd.DataFrame) -> pd.DataFrame:
    """
    Mock Sentiment Multiplier (0.8 – 1.2).

    In a real system this would come from an NLP pipeline scanning news
    headlines or social-media feeds.  Here we randomize it per row to
    simulate "market mood".
    
    Values < 1.0 indicate bearish sentiment, > 1.0 indicates bullish.
    We seed based on the date string so results are *reproducible*
    across runs (same date → same multiplier).
    """
    if df.empty:
        return df

    multipliers = []
    for date_str in df["date"]:
        # Deterministic seed per date so the dashboard is stable across refreshes
        seed = int("".join(c for c in date_str if c.isdigit()))
        rng = random.Random(seed)
        multipliers.append(round(rng.uniform(0.8, 1.2), 4))

    df["sentiment_multiplier"] = multipliers
    return df


# ─── 5. ML Predictions ───────────────────────────────────────────────────────

def predict_prices(df: pd.DataFrame, days_ahead: int = PREDICTION_DAYS) -> pd.DataFrame:
    """
    Simple Linear Regression to forecast the next N closing prices.

    Feature: ordinal day-index (0, 1, 2, …)
    Target:  closing price

    Linear Regression is intentionally simple here — the goal is to
    demonstrate an ML integration, not to beat the market.  A production
    system would use ARIMA / LSTM / Prophet.

    Predictions are appended as extra rows with `is_prediction = True`
    so the frontend can render them as dotted lines.
    """
    if df.empty or len(df) < 30:
        return df

    # Mark all existing rows as real data
    df["is_prediction"] = False

    # Build feature (day-index) and target (close)
    X = np.arange(len(df)).reshape(-1, 1)
    y = df["close"].values

    model = LinearRegression()
    model.fit(X, y)

    # Create future day indices
    future_X = np.arange(len(df), len(df) + days_ahead).reshape(-1, 1)
    predicted_close = model.predict(future_X)

    # Build placeholder rows for the predicted days
    last_date = pd.to_datetime(df["date"].iloc[-1])
    future_rows = []
    for i in range(days_ahead):
        future_date = last_date + pd.Timedelta(days=i + 1)
        # Skip weekends for realism
        while future_date.weekday() >= 5:
            future_date += pd.Timedelta(days=1)

        future_rows.append({
            "date": future_date.strftime("%Y-%m-%d"),
            "symbol": df["symbol"].iloc[0],
            "open": None,
            "high": None,
            "low": None,
            "close": round(float(predicted_close[i]), 2),
            "volume": None,
            "daily_return": None,
            "ma_7": None,
            "high_52w": None,
            "low_52w": None,
            "volatility_score": None,
            "sentiment_multiplier": None,
            "is_prediction": True,
        })

    prediction_df = pd.DataFrame(future_rows)
    df = pd.concat([df, prediction_df], ignore_index=True)

    return df


# ─── 6. Persistence ──────────────────────────────────────────────────────────

def save_to_database(df: pd.DataFrame, engine) -> None:
    """
    Upsert data into the `stock_data` table.

    We use `if_exists='append'` per-symbol after deleting stale rows,
    so re-running the pipeline refreshes the data without duplicates.
    """
    if df.empty:
        return

    symbol = df["symbol"].iloc[0]

    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM stock_data WHERE symbol = :sym"),
            {"sym": symbol},
        )

    df.to_sql("stock_data", engine, if_exists="append", index=False)
    print(f"  ✅  Saved {len(df)} rows for {symbol}")


def save_companies(engine) -> None:
    """
    Persist the COMPANIES mapping into a tiny lookup table.
    The /companies endpoint reads from here so there's a single
    source of truth.
    """
    companies_df = pd.DataFrame(
        [{"symbol": k, "name": v} for k, v in COMPANIES.items()]
    )
    companies_df.to_sql("companies", engine, if_exists="replace", index=False)
    print("  ✅  Saved companies lookup table")


# ─── 7. Orchestrator ─────────────────────────────────────────────────────────

def run_pipeline() -> None:
    """
    Full ETL pipeline: Fetch → Clean → Enrich → Predict → Store.
    Calling this function bootstraps (or refreshes) the entire database.
    """
    engine = create_engine(DATABASE_URL, echo=False)

    # Ensure the main table exists before we try to DELETE from it
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS stock_data (
                date TEXT,
                symbol TEXT,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                daily_return REAL,
                ma_7 REAL,
                high_52w REAL,
                low_52w REAL,
                volatility_score REAL,
                sentiment_multiplier REAL,
                is_prediction BOOLEAN
            )
        """))

    print("=" * 60)
    print("  Stock Data Intelligence — Pipeline Run")
    print("=" * 60)

    for symbol in COMPANIES:
        print(f"\n{'─' * 40}")
        print(f"  Processing: {symbol} ({COMPANIES[symbol]})")
        print(f"{'─' * 40}")

        raw = fetch_stock_data(symbol)
        cleaned = clean_data(raw)
        with_metrics = add_metrics(cleaned)
        with_vol = add_volatility_score(with_metrics)
        with_sent = add_sentiment_multiplier(with_vol)
        with_pred = predict_prices(with_sent)

        save_to_database(with_pred, engine)

    save_companies(engine)

    print("\n" + "=" * 60)
    print("  ✅  Pipeline complete — database is ready!")
    print("=" * 60)


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    run_pipeline()
