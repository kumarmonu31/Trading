from __future__ import annotations

import pandas as pd
import yfinance as yf
from datetime import time as dtime
from pathlib import Path
from typing import Optional, Tuple

from option_data import get_nifty_option_at_strike_nse, pretty_print_option


def download_ohlc(
    symbol: str,
    period: str = "10d",
    interval: str = "5m",
    tz: Optional[str] = "Asia/Kolkata",
    session: Optional[Tuple[str, str]] = None,   # ("09:15","15:30") for NSE; None = no filter
    resample: Optional[str] = None,              # e.g. "15min", "1h", "1d"
    out_prefix: Optional[str] = None,            # default = symbol sanitized
    auto_adjust: bool = False,
) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """
    Generic OHLCV downloader for any Yahoo symbol.

    Examples of `symbol`:
      - Nifty 50 index:      "^NSEI"
      - Bank Nifty index:    "^NSEBANK"
      - Single stock:        "RELIANCE.NS"
      - Forex:               "JPYUSD=X", "USDINR=X"
      - Crypto:              "BTC-USD"

    period:   "5d","10d","1mo","3mo","6mo","1y"...
    interval: "1m","2m","5m","15m","30m","60m","90m","1h","1d",...

    tz: target timezone for timestamps (None = leave as is).
    session: ("HH:MM","HH:MM") in target tz to keep only trading hours.
    resample: pandas offset alias, e.g. "15min", "1h". None = no resample.
    """
    # 1) Download (group_by="column" avoids MultiIndex headaches)
    df = yf.download(symbol, period=period, interval=interval,
                     auto_adjust=auto_adjust, progress=False,
                     group_by="column")
    if df.empty:
        raise SystemExit(f"No data for {symbol} period={period} interval={interval}.")

    # 2) Normalize columns
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=lambda c: str(c).strip().title().replace("Adj Close", "AdjClose"))
    # Ensure a Datetime column
    df = df.reset_index().rename(columns={"Datetime": "Datetime", "Date": "Datetime", "Index": "Datetime"})
    keep = [c for c in ["Datetime", "Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    df = df[keep].copy()
    # yfinance timestamps are UTC; make tz-aware, convert, then drop tz info
    if "Datetime" in df.columns:
        # treat as UTC if tz-naive; if tz-aware, convert
        dt = pd.to_datetime(df["Datetime"], utc=True, errors="coerce")
        if tz:
            dt = dt.dt.tz_convert(tz).dt.tz_localize(None)
        else:
            dt = dt.dt.tz_localize(None)
        df["Datetime"] = dt

    # 3) Optional session-hour filter (after TZ conversion!)
    if session is not None and "Datetime" in df.columns:
        start_str, end_str = session
        s_h, s_m = map(int, start_str.split(":"))
        e_h, e_m = map(int, end_str.split(":"))
        sh, eh = dtime(s_h, s_m), dtime(e_h, e_m)
        df = df[df["Datetime"].dt.time.between(sh, eh)]

    # # 4) Optional resample
    # df_res = None
    # if resample and "Datetime" in df.columns:
    #     agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    #     if "Volume" in df.columns:
    #         agg["Volume"] = "sum"
    #     df_res = (
    #         df.set_index("Datetime")
    #           .groupby(pd.Grouper(freq=resample, label="right", closed="right"))
    #           .agg(agg).dropna().reset_index()
    #     )

    # 5) Save
    safe_symbol = (out_prefix or symbol).replace("^", "").replace("=", "").replace("/", "_").replace(" ", "")
    out_csv = f"{safe_symbol}_{interval}.csv"
    # Show all columns (no "..."):
    pd.set_option("display.max_columns", None)

    # Show all rows (optional):
    pd.set_option("display.max_rows", None)

    # Show full width without truncating
    pd.set_option("display.width", None)
    print(df.tail(2))
    #df.to_csv(out_csv, index=False)

    # if df_res is not None:
    #     out_csv_res = f"{safe_symbol}_{resample}.csv"
    #     df_res.to_csv(out_csv_res, index=False)
    # else:
    #     out_csv_res = None

    # # Excel bundle
    # xlsx = f"{safe_symbol}_bundle.xlsx"
    # with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
    #     df.to_excel(w, sheet_name=f"{interval}", index=False)
    #     if df_res is not None:
    #         df_res.to_excel(w, sheet_name=f"{resample}", index=False)
    #
    # print(f"[OK] {symbol}: saved {out_csv}" + (f", {out_csv_res}" if out_csv_res else "") + f", and {xlsx}")
    return df, None  # df_res

def get_nifty_option_at_strike(
    strike_price: float,
    expiry: str | None = None,
    option_type: str = "both",   # "call", "put", or "both"
    symbol: str = "^NSEI"        # NIFTY 50 on Yahoo Finance
):
    """
    Fetch NIFTY50 option data at a given strike.

    Parameters
    ----------
    strike_price : float
        Desired strike price (e.g., 25000).
    expiry : str | None
        Expiry date in 'YYYY-MM-DD'. If None, picks the nearest available expiry.
    option_type : {"call","put","both"}
        Which side(s) to return.
    symbol : str
        Underlying Yahoo Finance symbol. Default is '^NSEI' (Nifty 50).

    Returns
    -------
    result : dict
        Keys: 'call' and/or 'put' (each a DataFrame with useful columns).
    chosen_expiry : str
        The expiry used for the query.
    """
    if option_type not in {"call", "put", "both"}:
        raise ValueError("option_type must be 'call', 'put', or 'both'.")

    ticker = yf.Ticker(symbol)
    expiries = ticker.options
    if not expiries:
        raise RuntimeError(f"No option expiries found for {symbol} on Yahoo Finance.")

    # Pick nearest expiry if none provided
    chosen_expiry = expiry or expiries[0]

    # Fetch the option chain
    chain = ticker.option_chain(chosen_expiry)
    calls = chain.calls.copy()
    puts  = chain.puts.copy()

    # Helper to select exact or nearest strike and keep useful columns
    def pick_side(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame()

        # Try exact match
        exact = df[df["strike"] == float(strike_price)]
        note = "exact match"
        if exact.empty:
            # Fall back to nearest strike
            nearest_idx = (df["strike"] - float(strike_price)).abs().idxmin()
            exact = df.loc[[nearest_idx]].copy()
            note = "nearest available"

        useful_cols = [
            "contractSymbol","lastTradeDate","strike","lastPrice",
            "bid","ask","change","percentChange","inTheMoney",
            "volume","openInterest","impliedVolatility","currency"
        ]
        have_cols = [c for c in useful_cols if c in exact.columns]
        exact = exact[have_cols]
        exact["match_note"] = note
        return exact.reset_index(drop=True)

    result = {}
    if option_type in {"call", "both"}:
        result["call"] = pick_side(calls)
    if option_type in {"put", "both"}:
        result["put"] = pick_side(puts)

    return result, chosen_expiry

# ------------------ Examples ------------------
if __name__ == "__main__":
    # NSE examples (IST, NSE cash hours)
    # NIFTY 50, 5m → 15m
    print("NIFTY 50")
    data,df2= download_ohlc("^NSEI", period="5d", interval="5m",
                  tz="Asia/Kolkata", session=("09:15", "15:30"),
                  resample="5min", out_prefix="NIFTY50")

    print("Expire Data ")
    expiry_date = "2025-10-28"
    strike = 25750
    data, exp_used, strike_used = get_nifty_option_at_strike_nse(
        strike_price=strike,
        expiry=expiry_date,
        option_type="both"
    )
    print(data)



    # # BANKNIFTY, 5m → 15m
    # download_ohlc("^NSEBANK", period="10d", interval="5m",
    #               tz="Asia/Kolkata", session=("09:15", "15:30"),
    #               resample="15min", out_prefix="BANKNIFTY")
    #
    # # Single stock (REL), 15m bars (no resample)
    # download_ohlc("RELIANCE.NS", period="1mo", interval="15m",
    #               tz="Asia/Kolkata", session=("09:15", "15:30"),
    #               resample=None, out_prefix="RELIANCE")
    #
    # # FX example (JPY/USD; forex runs nearly 24h, so no session filter)
    # download_ohlc("JPYUSD=X", period="10d", interval="15m",
    #               tz="Asia/Kolkata", session=None,
    #               resample="1h", out_prefix="JPYUSD")
