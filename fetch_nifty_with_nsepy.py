from datetime import date, timedelta
import pandas as pd
from nsepy import get_history
from nsepy.derivatives import get_expiry_date

# ---------- User settings ----------
# Date range (daily candles)
END   = date.today()
START = END - timedelta(days=365)   # last ~1 year

# Pick an expiry (monthly) for index derivatives.
# Use get_expiry_date to fetch the official NSE expiry for a month/year.
EXPIRY = get_expiry_date(year=END.year, month=END.month)  # nearest monthly
# Example: override if you want a specific older month:
# EXPIRY = get_expiry_date(2025, 8)

# A representative strike for options example (adjust around current spot)
NIFTY_SAMPLE_STRIKE = 24900
NIFTY_OPT_TYPE = "PE"   # "CE" or "PE"

# ---------- Fetchers ----------
def fetch_nifty_spot(start: date, end: date) -> pd.DataFrame:
    """
    Daily NIFTY 50 index history (OHLC, Volume, VWAP…).
    """
    df = get_history(symbol="NIFTY", start=start, end=end, index=True)
    df.index.name = "Date"
    return df.reset_index()

def fetch_nifty_futures(start: date, end: date, expiry: date) -> pd.DataFrame:
    """
    NIFTY index futures (daily) for a given monthly expiry.
    """
    df = get_history(symbol="NIFTY",
                     start=start, end=end,
                     index=True, futures=True,
                     expiry_date=expiry)
    df.index.name = "Date"
    return df.reset_index()

def fetch_nifty_options(start: date, end: date, expiry: date,
                        strike: int, option_type: str) -> pd.DataFrame:
    """
    NIFTY index options (daily) for a given strike/expiry.
    option_type: "CE" or "PE"
    """
    df = get_history(symbol="NIFTY",
                     start=start, end=end,
                     index=True,
                     option_type=option_type,
                     strike_price=strike,
                     expiry_date=expiry)
    df.index.name = "Date"
    return df.reset_index()

# ---------- Run ----------
spot_df = fetch_nifty_spot(START, END)
fut_df  = fetch_nifty_futures(START, END, EXPIRY)
opt_df  = fetch_nifty_options(START, END, EXPIRY, NIFTY_SAMPLE_STRIKE, NIFTY_OPT_TYPE)

# ---------- Save ----------
spot_df.to_csv("nifty50_spot_daily.csv", index=False)
fut_df.to_csv("nifty50_futures_daily.csv", index=False)
opt_df.to_csv(f"nifty50_{NIFTY_SAMPLE_STRIKE}{NIFTY_OPT_TYPE}_{EXPIRY}.csv", index=False)

with pd.ExcelWriter("nifty50_data_bundle.xlsx", engine="openpyxl") as w:
    spot_df.to_excel(w, sheet_name="NIFTY_Spot_Daily", index=False)
    fut_df.to_excel(w,  sheet_name=f"Futures_{EXPIRY}", index=False)
    opt_df.to_excel(w,  sheet_name=f"Options_{NIFTY_SAMPLE_STRIKE}{NIFTY_OPT_TYPE}_{EXPIRY}", index=False)

print("Saved: nifty50_spot_daily.csv, nifty50_futures_daily.csv, options CSV, and nifty50_data_bundle.xlsx")
print(f"Expiry used: {EXPIRY}  |  Example strike: {NIFTY_SAMPLE_STRIKE} {NIFTY_OPT_TYPE}")
