"""
main.py — FastAPI Backend for Stock Data Intelligence Dashboard
================================================================
This module exposes the REST API that the frontend consumes.  It also
serves the static frontend files so the entire app runs from a single
`uvicorn main:app` command.

Endpoints:
  GET /                          → Serves index.html (the dashboard UI)
  GET /companies                 → List of tracked stock symbols + names
  GET /data/{symbol}             → Last 30 days of stock data + predictions
  GET /summary/{symbol}          → 52-week high/low, avg close, volatility
  GET /compare?symbol1=&symbol2= → Side-by-side closing prices & returns

Caching:
  We use `functools.lru_cache` on the heavy-lift DB query functions.
  The cache is keyed on (symbol, current_date) so data refreshes daily
  but repeat requests within the same day are instant.
"""

import datetime as dt
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text

from data_engine import DATABASE_URL, run_pipeline

# ─── App Setup ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Stock Data Intelligence Dashboard",
    description=(
        "A production-ready API for stock data analytics, featuring "
        "cleaned historical data, volatility scoring, mock sentiment "
        "analysis, and ML-based price predictions."
    ),
    version="1.0.0",
)

# Allow the frontend (served from the same origin) to call the API.
# In production you'd lock this down, but for a local dev/demo setup
# we keep it open.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database engine — single instance reused across requests.
engine = create_engine(DATABASE_URL, echo=False)


# ─── Startup Event ────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup_event():
    """
    On first launch, check if the database exists and has data.
    If not, run the data pipeline to bootstrap it.
    This means the user can do `uvicorn main:app` and everything
    "just works" without a separate setup step.
    """
    db_path = Path("stock_data.db")
    needs_init = False

    if not db_path.exists():
        needs_init = True
    else:
        # DB file exists but might be empty (e.g. first Docker build)
        try:
            with engine.connect() as conn:
                result = conn.execute(text(
                    "SELECT COUNT(*) FROM stock_data"
                )).scalar()
                if result == 0:
                    needs_init = True
        except Exception:
            needs_init = True

    if needs_init:
        print("\n🚀 First run detected — bootstrapping database via data pipeline...")
        try:
            run_pipeline()
            print("🚀 Database ready!\n")
        except Exception as e:
            print(f"\n⚠️ Warning: Could not download fresh data during startup: {e}")
            print("⚠️ The server will still start, but the dashboard might be empty.")


# ─── Caching Helpers ──────────────────────────────────────────────────────────
#
# `lru_cache` needs hashable arguments, so we include today's date as
# a cache key.  This gives us "free" caching for repeated requests
# within the same day, while ensuring the data refreshes on a new day.

def _today() -> str:
    """Return today's date as a string — used as a cache-busting key."""
    return dt.date.today().isoformat()


@lru_cache(maxsize=64)
def _get_recent_data(symbol: str, today: str) -> list[dict]:
    """
    Fetch the last 30 calendar days of real data + any prediction rows
    for a given symbol.  Results are cached per (symbol, date).
    """
    query = text("""
        SELECT * FROM stock_data
        WHERE symbol = :sym
          AND (
              date >= date(:today, '-30 days')
              OR is_prediction = 1
          )
        ORDER BY date ASC
    """)

    with engine.connect() as conn:
        df = pd.read_sql(query, conn, params={"sym": symbol, "today": today})

    if df.empty:
        return []

    # Replace NaN / NaT with None for clean JSON serialization
    df = df.astype(object).where(pd.notnull(df), None)
    return df.to_dict(orient="records")


@lru_cache(maxsize=64)
def _get_summary(symbol: str, today: str) -> dict:
    """
    Compute summary stats from the full 2-year dataset.
    Cached so the potentially-expensive aggregation runs once per day.
    """
    query = text("""
        SELECT * FROM stock_data
        WHERE symbol = :sym AND is_prediction = 0
        ORDER BY date ASC
    """)

    with engine.connect() as conn:
        df = pd.read_sql(query, conn, params={"sym": symbol})

    if df.empty:
        return {}

    # 52-week window = most recent 252 trading days
    recent_252 = df.tail(252)

    summary = {
        "symbol": symbol,
        "high_52w": round(float(recent_252["high"].max()), 2),
        "low_52w": round(float(recent_252["low"].min()), 2),
        "avg_close": round(float(recent_252["close"].mean()), 2),
        "current_volatility": round(
            float(df["volatility_score"].iloc[-1])
            if pd.notnull(df["volatility_score"].iloc[-1])
            else 0.0,
            4,
        ),
        "latest_close": round(float(df["close"].iloc[-1]), 2),
        "latest_date": df["date"].iloc[-1],
        "total_data_points": len(df),
    }
    return summary


@lru_cache(maxsize=32)
def _get_compare_data(symbol1: str, symbol2: str, today: str) -> dict:
    """
    Merge closing prices and daily returns for two symbols on the same
    date axis.  An inner join ensures we only compare dates where both
    traded.
    """
    query = text("""
        SELECT date, symbol, close, daily_return
        FROM stock_data
        WHERE symbol IN (:s1, :s2)
          AND is_prediction = 0
          AND date >= date(:today, '-365 days')
        ORDER BY date ASC
    """)

    with engine.connect() as conn:
        df = pd.read_sql(query, conn, params={"s1": symbol1, "s2": symbol2, "today": today})

    if df.empty:
        return {"dates": [], "symbol1": {}, "symbol2": {}}

    # Pivot so each symbol is a column — inner join drops non-overlapping dates
    pivot_close = df.pivot_table(index="date", columns="symbol", values="close")
    pivot_return = df.pivot_table(index="date", columns="symbol", values="daily_return")

    # Drop rows where either symbol has no data
    pivot_close.dropna(inplace=True)
    pivot_return.dropna(inplace=True)

    common_dates = sorted(set(pivot_close.index) & set(pivot_return.index))

    result = {
        "dates": common_dates,
        "symbol1": {
            "symbol": symbol1,
            "close": [round(float(pivot_close.loc[d, symbol1]), 2) for d in common_dates] if symbol1 in pivot_close.columns else [],
            "daily_return": [round(float(pivot_return.loc[d, symbol1]), 4) for d in common_dates] if symbol1 in pivot_return.columns else [],
        },
        "symbol2": {
            "symbol": symbol2,
            "close": [round(float(pivot_close.loc[d, symbol2]), 2) for d in common_dates] if symbol2 in pivot_close.columns else [],
            "daily_return": [round(float(pivot_return.loc[d, symbol2]), 4) for d in common_dates] if symbol2 in pivot_return.columns else [],
        },
    }
    return result


# ─── API Endpoints ────────────────────────────────────────────────────────────

@app.get("/companies", tags=["Core"])
async def get_companies():
    """
    Return all tracked stock symbols with their full company names.
    The frontend sidebar is populated from this endpoint.
    """
    try:
        with engine.connect() as conn:
            df = pd.read_sql(text("SELECT * FROM companies"), conn)
        return df.to_dict(orient="records")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.get("/data/{symbol}", tags=["Core"])
async def get_stock_data(symbol: str):
    """
    Return the last 30 days of cleaned stock data for a given symbol,
    including volatility scores and ML-predicted prices.

    Prediction rows are flagged with `is_prediction: true` so the
    frontend can style them differently (dotted line).
    """
    symbol = symbol.upper()
    data = _get_recent_data(symbol, _today())

    if not data:
        raise HTTPException(
            status_code=404,
            detail=f"No data found for symbol '{symbol}'. "
                   f"Make sure the pipeline has been run.",
        )

    return {"symbol": symbol, "count": len(data), "data": data}


@app.get("/summary/{symbol}", tags=["Analytics"])
async def get_summary(symbol: str):
    """
    Return a high-level summary for a stock:
      • 52-week High & Low
      • Average closing price (over 52 weeks)
      • Current Volatility Score
      • Latest close price & date
    """
    symbol = symbol.upper()
    summary = _get_summary(symbol, _today())

    if not summary:
        raise HTTPException(
            status_code=404,
            detail=f"No data found for symbol '{symbol}'.",
        )

    return summary


@app.get("/compare", tags=["Analytics"])
async def compare_stocks(
    symbol1: str = Query(..., description="First stock symbol"),
    symbol2: str = Query(..., description="Second stock symbol"),
):
    """
    Compare two stocks side-by-side.  Returns merged closing prices
    and daily returns on a common date axis (last 1 year).

    Useful for correlation analysis — if two stocks move together,
    diversification benefit is low.
    """
    symbol1 = symbol1.upper()
    symbol2 = symbol2.upper()

    if symbol1 == symbol2:
        raise HTTPException(
            status_code=400,
            detail="Please select two different symbols to compare.",
        )

    result = _get_compare_data(symbol1, symbol2, _today())

    if not result["dates"]:
        raise HTTPException(
            status_code=404,
            detail=f"No overlapping data found for {symbol1} and {symbol2}.",
        )

    return result


# ─── Refresh Endpoint ─────────────────────────────────────────────────────────

@app.post("/refresh", tags=["Admin"])
async def refresh_data():
    """
    Re-run the full data pipeline to fetch fresh market data.
    This clears the LRU caches so subsequent requests reflect
    the updated dataset.
    """
    try:
        run_pipeline()
        # Clear all caches
        _get_recent_data.cache_clear()
        _get_summary.cache_clear()
        _get_compare_data.cache_clear()
        return {"status": "success", "message": "Data refreshed successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Pipeline error: {str(e)}")


# ─── Static File Serving ──────────────────────────────────────────────────────
#
# Mount the `static/` directory so HTML / CSS / JS are served directly.
# The root route returns index.html for a clean URL experience.

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
async def root():
    """Serve the main dashboard page."""
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
