#!/usr/bin/env python3
"""
build_gpt_prompt_no_oi.py

Builds a SYSTEM + USER prompt for GPT for Forex scalp signals (NO Option-Chain / OI).
Edit CONFIG at top to change symbol, period, interval, template choice, and number of candles.

Output:
 - prints the prompt
 - saves prompt to CONFIG['output_prompt_file'] (default: gpt_prompt_no_oi.txt)
"""
from typing import Dict, Any, List
import pandas as pd
import numpy as np
import json
import os
import datetime as dt

from Test import download_ohlc

# -------------------------
# CONFIG (edit values here)
# -------------------------
CONFIG: Dict[str, Any] = {
    # data download params (used with your download_ohlc; function must be importable)
    # """
    #  Examples of `symbol`:
    #   - Nifty 50 index:      "^NSEI"
    #   - Bank Nifty index:    "^NSEBANK"
    #   - Single stock:        "RELIANCE.NS"
    #   - Forex:               "JPYUSD=X", "USDINR=X"
    #   - Crypto:              "BTC-USD"
    # """
    "symbol": "BTC-USD",         # USDJPY=X ,EURUSD=X, GC=F your forex symbol NSEI ,GC=F
    "period": "5d",
    "interval": "5m",
    "tz": "Asia/Kolkata",
    "session": ("00:00", "23:59"),
    "resample": "5min",
    "out_prefix": "BTC-USD",

    # which user template to use: 'T1' (short) or 'T2' (detailed SMC + indicators)
    "template": "T2",

    # how many 5m candles to include (oldest -> newest). Keep small to save tokens.
    "candles_to_include": 60,

    # output file
    "output_prompt_file": "/Users/monusingh/Documents/Trading/app/forex_prompt/gpt_prompt_no_oi.txt",
}

# -------------------------
# Try import user's download_ohlc
# -------------------------
_HAS_DOWNLOAD = True
try:
      # type: ignore
    _HAS_DOWNLOAD = True
except Exception:
    _HAS_DOWNLOAD = True

# -------------------------
# Indicator helpers
# -------------------------
def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()

def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    ma_up = up.ewm(alpha=1/period, adjust=False).mean()
    ma_down = down.ewm(alpha=1/period, adjust=False).mean()
    rs = ma_up / (ma_down + 1e-9)
    return 100 - (100 / (1 + rs))

def macd(series: pd.Series, fast=12, slow=26, signal=9) -> pd.DataFrame:
    fast_e = ema(series, fast)
    slow_e = ema(series, slow)
    macd_line = fast_e - slow_e
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "macd_signal": signal_line, "macd_hist": hist})

def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df['High']
    low = df['Low']
    close = df['Close']
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=1).mean()

def vwap(df: pd.DataFrame) -> pd.Series:
    if 'Volume' not in df.columns:
        return pd.Series([np.nan]*len(df), index=df.index)
    tp = (df['High'] + df['Low'] + df['Close']) / 3
    pv = tp * df['Volume']
    return pv.cumsum() / df['Volume'].cumsum()

# -------------------------
# Data fetch / fallback
# -------------------------
def fetch_ohlc(cfg: Dict[str,Any]) -> pd.DataFrame:
    if _HAS_DOWNLOAD:
        try:
            out = download_ohlc(cfg["symbol"],
                                period=cfg["period"],
                                interval=cfg["interval"],
                                tz=cfg["tz"],
                                session=cfg["session"],
                                resample=cfg["resample"],
                                out_prefix=cfg["out_prefix"])
            # download_ohlc may return (df5, df2) - pick first
            df = out[0] if isinstance(out, (list, tuple)) else out
            if not isinstance(df, pd.DataFrame):
                raise ValueError("download_ohlc returned unexpected type")
            return df
        except Exception as e:
            print("Warning: download_ohlc failed:", e, "→ falling back to synthetic data.")
    # synthetic fallback (useful for testing)
    tf_minutes = int(''.join(filter(str.isdigit, cfg.get("interval","5m")))) or 5
    periods = max(200, cfg.get("candles_to_include", 60) + 20)
    end = pd.Timestamp.now(tz=cfg.get("tz", None))
    rng = pd.date_range(end=end, periods=periods, freq=f"{tf_minutes}T")
    np.random.seed(42)
    # small fx-like movements
    price = np.cumsum(np.random.normal(loc=0, scale=0.0008, size=len(rng))) + 1.1000
    vol = np.abs(np.random.normal(loc=1000, scale=300, size=len(rng))).astype(int)
    df = pd.DataFrame({
        "Open": price + np.random.normal(0,0.0001,len(rng)),
        "High": price + np.abs(np.random.normal(0.0003,0.0001,len(rng))),
        "Low": price - np.abs(np.random.normal(0.0003,0.0001,len(rng))),
        "Close": price + np.random.normal(0,0.0001,len(rng)),
        "Volume": vol
    }, index=rng)
    df.index.name = "Datetime"
    return df

# -------------------------
# Format candles compactly
# -------------------------
def candles_to_list_of_lists(df: pd.DataFrame, n: int) -> List[List[Any]]:
    df2 = df.tail(n).copy()
    out = []
    for idx, row in df2.iterrows():
        ts = pd.Timestamp(idx).isoformat()
        if "Volume" in df2.columns:
            out.append([ts, float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"]), int(row["Volume"])])
        else:
            out.append([ts, float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"])])
    return out

# -------------------------
# Templates (no OI)
# -------------------------
SYSTEM_PROMPT = """
You are an expert Forex intraday analyst combining Smart Money Concepts (SMC) and classic indicators.
Given structured 5-minute candle history (and optional 1-minute context), analyze if a high-probability
scalp trade is available for the provided forex pair. Use SMC (BOS, CHoCH, Order Blocks, FVG, liquidity),
Return JSON ONLY following the schema in the user prompt.
""".strip()

# Short template (T1)
USER_TEMPLATE_T1 = """
INPUT:
- Indicators: {indicators}
- 5m candles (oldest->newest): {candles_5m}

TASK:
1) Detect SMC features on the 5m timeframe (market_structure, BOS/CHoCH, order_blocks, fvg, liquidity zones).
2) Combine SMC features with indicators and decide whether a short-term scalp trade (intraday) is appropriate.
3) If NO trade: set recommendation.action to "WAIT". If YES: provide one recommended trade with:
   - action: BUY | SELL
   - entry_min, entry_max (numeric zone to enter)
   - stop_loss (numeric)
   - target (numeric)
   - confidence (0.0 - 1.0)
   - probability (0 - 100)%
   - notes (optional)
4) Provide 'reason' (brief) and 'rules_used' array (SMC checks & indicator checks).

Return JSON EXACTLY as:
{{
  "market_structure": "...",
  "smc_summary": {{...}},
  "recommendation": {{"action":"...","entry_min":0.0,"entry_max":0.0,"stop_loss":0.0,"target":0.0,"confidence":0.0,"probability":0.0,"notes":""}},
  "reason": "...",
  "rules_used": [...],
  "raw_smc_details": {{...}}
}}
""".strip()

# Detailed SMC+indicators template (T2)
USER_TEMPLATE_T2 = """
INPUT:
- 5m Candles (oldest->newest): {candles_5m}
- 15m Candles (oldest->newest): {candles_15m}

TASK:
1) Perform Smart Money Concepts (SMC) analysis on 5-minute data:
   Detect market structure (bullish/bearish), BOS, CHoCH, order blocks (OB), fair value gaps (FVG), and liquidity zones.
2) Compute and interpret indicators: EMA(9,21,50), RSI(14), MACD(12,26,9), ATR(14), VWAP (if available).
3) Combine SMC and indicators to decide if a short-term scalp exists (intraday). Reject trades if indicators conflict with structure.
4) If NO trade: set recommendation.action = "WAIT".
   If YES: provide one trade setup with:
      - action: BUY | SELL
      - entry_min, entry_max (numeric zone)
      - stop_loss
      - target
      - confidence (0.0–1.0)
      - probability (0–100)
      - notes (optional)
5) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "bias": "...",
  "technical_indicators": {{
    "EMA_9": 0.0,
    "EMA_21": 0.0,
    "EMA_50": 0.0,
    "RSI_14": 0.0,
    "MACD": 0.0,
    "MACD_Signal": 0.0,
    "ATR_14": 0.0,
    "VWAP": 0.0,
    "Last_Close": 0.0
  }},
  "smc_summary": {{ }},
  "recommendation": {{
      "action": "...",
      "entry_min": 0.0,
      "entry_max": 0.0,
      "stop_loss": 0.0,
      "target": 0.0,
      "confidence": 0.0,
      "probability": 0.0,
      "notes": ""
  }},
  "entry_conditions_met": [],
  "disqualifiers": [],
  "reason": "...",
  "rules_used": [],
  "raw_smc_details": {{ }}
}}
""".strip()

# -------------------------
# Build the prompt
# -------------------------
def compute_indicators_and_pack(df: pd.DataFrame) -> Dict[str,Any]:
    dfc = df[['Open','High','Low','Close']].astype(float).copy()
    if 'Volume' in df.columns:
        dfc['Volume'] = df['Volume'].astype(float)
    dfc['EMA_9'] = ema(dfc['Close'], 9)
    dfc['EMA_21'] = ema(dfc['Close'], 21)
    dfc['EMA_50'] = ema(dfc['Close'], 50)
    dfc['SMA_50'] = dfc['Close'].rolling(50, min_periods=1).mean()
    dfc['RSI_14'] = rsi(dfc['Close'], 14)
    mac = macd(dfc['Close'], 12, 26, 9)
    dfc = pd.concat([dfc, mac], axis=1)
    dfc['ATR_14'] = atr(dfc, 14)
    dfc['VWAP'] = vwap(dfc)
    latest = dfc.iloc[-1]
    indicators = {
        "EMA_9": float(latest.get("EMA_9", np.nan)) if not pd.isna(latest.get("EMA_9")) else None,
        "EMA_21": float(latest.get("EMA_21", np.nan)) if not pd.isna(latest.get("EMA_21")) else None,
        "EMA_50": float(latest.get("EMA_50", np.nan)) if not pd.isna(latest.get("EMA_50")) else None,
        "SMA_50": float(latest.get("SMA_50", np.nan)) if not pd.isna(latest.get("SMA_50")) else None,
        "RSI_14": float(latest.get("RSI_14", np.nan)) if not pd.isna(latest.get("RSI_14")) else None,
        "MACD": float(latest.get("macd", np.nan)) if not pd.isna(latest.get("macd")) else None,
        "MACD_Signal": float(latest.get("macd_signal", np.nan)) if not pd.isna(latest.get("macd_signal")) else None,
        "MACD_Hist": float(latest.get("macd_hist", np.nan)) if not pd.isna(latest.get("macd_hist")) else None,
        "ATR_14": float(latest.get("ATR_14", np.nan)) if not pd.isna(latest.get("ATR_14")) else None,
        "VWAP": float(latest.get("VWAP")) if not pd.isna(latest.get("VWAP")) else None,
        "Last_Close": float(latest.get("Close", np.nan))
    }
    return {"indicators": indicators, "df_with_ind": dfc}

def build_prompt(cfg: Dict[str,Any]) -> str:
    # fetch data
    df = fetch_ohlc(cfg)
    cfg = { **cfg, "interval": "15m" }
    df15 = fetch_ohlc(cfg)
    if df is None or df.empty:
        raise RuntimeError("No OHLC data available")
    N = int(cfg.get("candles_to_include", 60))
    # compute indicators on a buffer of data then take last N candles for the template
    df = df.tail(max(N + 50, N))  # keep room for indicators smoothing
    packed = compute_indicators_and_pack(df)
    indicators = packed["indicators"]
    df_ind = packed["df_with_ind"]

    # format candles oldest->newest (limit to N)
    candles = candles_to_list_of_lists(df_ind, N)
    candles15 = candles_to_list_of_lists(df15, N)

    # choose template
    template_choice = cfg.get("template", "T2").upper()
    system = SYSTEM_PROMPT
    indicators_compact = json.dumps(indicators, separators=(",", ":"), sort_keys=True)
    candles_compact = json.dumps(candles, separators=(",", ":"), ensure_ascii=False)
    candles_compact15 = json.dumps(candles15, separators=(",", ":"), ensure_ascii=False)

    if template_choice == "T1":
        user = USER_TEMPLATE_T1.format(candles_15m=candles_compact15, candles_5m=candles_compact)
    else:
        user = USER_TEMPLATE_T2.format(candles_5m=candles_compact, candles_15m=candles_compact15)

    meta = {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "symbol": cfg.get("symbol"),
        "period": cfg.get("period"),
        "interval": cfg.get("interval"),
        "candles_included": N
    }
    meta_block = f"### METADATA: {json.dumps(meta, ensure_ascii=False)}\n\n"
    full_prompt = meta_block + "SYSTEM_PROMPT:\n" + system + "\n\nUSER_PROMPT:\n" + user
    return full_prompt

# -------------------------
# Main
# -------------------------
def main():
    prompt = build_prompt(CONFIG)
    out_file = CONFIG.get("output_prompt_file", "gpt_prompt_no_oi.txt")
    try:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(prompt)
        print(f"Prompt saved to {out_file}")
    except Exception as e:
        print("Failed to save prompt file:", e)
    print("\n=== PROMPT PREVIEW (first 800 chars) ===\n")
    print(prompt[:800])
    print("\n=== END PREVIEW ===\n")
    print("Full prompt:\n")
    print(prompt)

if __name__ == "__main__":
    main()
