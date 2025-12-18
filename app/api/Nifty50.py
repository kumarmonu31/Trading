"""
Nifty50.py

Utility module to run a full SMC + indicator + OI analysis using ChatGPT.

Usage:
    from chatgpt import analyze_5m
    result = await analyze_5m(df_5m, oi_chain_df, indicators=ind_dict)

Inputs:
- df_5m: pandas.DataFrame with columns ['dt','open','high','low','close','volume'] (oldest->newest)
- oi_chain: pandas.DataFrame or list-of-dicts with columns ['strike','type','oi','change_oi','iv','bid','ask','expiry'] (optional)
- indicators: optional dict of precomputed indicators (ema20, ema50, rsi, macd, atr, vwap...)

Returns:
- dict parsed from the model following the agreed schema (recommendation, reason, smc_summary, etc.)

Notes:
- Requires OPENAI_API_KEY and optional OPENAI_MODEL env vars.
- This module uses httpx to call OpenAI's chat completions endpoint. No API key is shipped here.
- There's a simple deterministic SMC fallback if the LLM call fails: it will still attempt to detect basic BOS/OB/FVG.

"""

import os
import json
from typing import Optional, Dict, Any, List
import datetime

import pandas as pd
import httpx
from kiteconnect import KiteConnect

from Test import download_ohlc
from app.Utils.nse_utils import nse_dict_to_df
from app.Utils.prompts import USER_TEMPLATE_2, USER_TEMPLATE_3, SYSTEM_PROMPT, USER_TEMPLATE_WITH_SL_AND_TARGET_CORRECT, \
    USER_TEMPLATE_WITH_SL_AND_TARGET_CORRECT_MULTI_TARGET, USER_TEMPLATE_WITH_LIQUIDITY_SWIP
from get_opetion_data import get_nifty_option_chain_kite



OPENAI_API = os.getenv("OPENAI_API_KEY")
OPENAI_URL = "https://api.openai.com/v1/chat/completions" #os.getenv("OPENAI_URL", "https://api.openai.com/v1/chat/completions")
OPENAI_MODEL = "gpt-4o-mini" #os.getenv("OPENAI_MODEL", "gpt-4o-mini") gpt-4o

# -----------------------------
# Helpers: OI summary computation
# -----------------------------

def compute_oi_summary_from_df(oi_df: pd.DataFrame) -> Dict[str, Any]:
    """Compute compact OI summary used in prompts. Accepts DataFrame or list-of-dicts."""
    if oi_df is None or len(oi_df) == 0:
        return {}
    df = oi_df.copy()
    # normalize
    expected = ['strike','type','oi','change_oi','iv','bid','ask','expiryDate']
    for col in expected:
        if col not in df.columns:
            df[col] = None
    # numeric conversions
    df['strike'] = pd.to_numeric(df['strike'], errors='coerce')
    df['oi'] = pd.to_numeric(df['oi'], errors='coerce').fillna(0.0)
    df['change_oi'] = pd.to_numeric(df['change_oi'], errors='coerce').fillna(0.0)
    # split calls/puts
    calls = df[df['type'].str.upper() == 'CE'] if 'type' in df.columns else df[df['type']=='CE']
    puts  = df[df['type'].str.upper() == 'PE'] if 'type' in df.columns else df[df['type']=='PE']
    total_call_oi = float(calls['oi'].sum()) if not calls.empty else 0.0
    total_put_oi  = float(puts['oi'].sum()) if not puts.empty else 0.0
    pcr = float(total_put_oi / (total_call_oi + 1e-9)) if (total_call_oi + total_put_oi) > 0 else None

    top_calls = []
    top_puts = []
    max_call_strike = None
    max_put_strike = None
    try:
        if not calls.empty:
            top_calls = calls.sort_values('oi', ascending=False).head(5)[['strike','oi']].to_dict('records')
            max_call_strike = float(calls.loc[calls['oi'].idxmax()]['strike'])
        if not puts.empty:
            top_puts = puts.sort_values('oi', ascending=False).head(5)[['strike','oi']].to_dict('records')
            max_put_strike = float(puts.loc[puts['oi'].idxmax()]['strike'])
    except Exception:
        pass

    change_call = float(calls['change_oi'].sum()) if (not calls.empty and 'change_oi' in calls.columns) else None
    change_put  = float(puts['change_oi'].sum()) if (not puts.empty and 'change_oi' in puts.columns) else None

    grp = df.groupby('strike')['oi'].sum().reset_index().sort_values('oi', ascending=False)
    max_pain_strike = float(grp.iloc[0]['strike']) if not grp.empty else None

    return {
        "total_call_oi": total_call_oi,
        "total_put_oi": total_put_oi,
        "pcr": pcr,
        "max_oi_call_strike": max_call_strike,
        "max_oi_put_strike": max_put_strike,
        "top_5_call_oi": top_calls,
        "top_5_put_oi": top_puts,
        "oi_change_call": change_call,
        "oi_change_put": change_put,
        "max_pain_strike": max_pain_strike
    }

# -----------------------------
# Simple deterministic SMC fallback (very lightweight)
# -----------------------------

def basic_smc_detect(df_5m: pd.DataFrame) -> Dict[str, Any]:
    """Return a minimal SMC summary to use if LLM unavailable."""
    if df_5m is None or len(df_5m) < 5:
        return {"note": "not enough data"}
    closes = df_5m['close']
    ema20 = closes.ewm(span=20, adjust=False).mean().iloc[-1] if len(closes) >= 20 else closes.ewm(span=8, adjust=False).mean().iloc[-1]
    ema50 = closes.ewm(span=50, adjust=False).mean().iloc[-1] if len(closes) >= 50 else closes.ewm(span=20, adjust=False).mean().iloc[-1]
    structure = 'bullish' if ema20 > ema50 else 'bearish'

    highs = df_5m['high']
    lows = df_5m['low']
    bos = 'NONE'
    if highs.iloc[-1] > highs.iloc[-2]:
        bos = 'BOS_UP'
    elif lows.iloc[-1] < lows.iloc[-2]:
        bos = 'BOS_DOWN'

    # naive find last bullish/bearish OB
    ob = None
    for i in range(len(df_5m)-3, 0, -1):
        if df_5m['close'].iloc[i] > df_5m['open'].iloc[i] and df_5m['close'].iloc[i+1] < df_5m['open'].iloc[i+1]:
            ob = {"type": "bearish", "zone": [float(df_5m['low'].iloc[i]), float(df_5m['high'].iloc[i])], "index": int(i)}
            break
        if df_5m['close'].iloc[i] < df_5m['open'].iloc[i] and df_5m['close'].iloc[i+1] > df_5m['open'].iloc[i+1]:
            ob = {"type": "bullish", "zone": [float(df_5m['low'].iloc[i]), float(df_5m['high'].iloc[i])], "index": int(i)}
            break

    # simple FVG detection
    fvg = None
    for i in range(len(df_5m)-3, 1, -1):
        if df_5m['low'].iloc[i] > df_5m['high'].iloc[i-2]:
            fvg = {"type": "bullish_gap", "zone": [float(df_5m['high'].iloc[i-2]), float(df_5m['low'].iloc[i])], "index": int(i)}
            break
        if df_5m['high'].iloc[i] < df_5m['low'].iloc[i-2]:
            fvg = {"type": "bearish_gap", "zone": [float(df_5m['high'].iloc[i]), float(df_5m['low'].iloc[i-2])], "index": int(i)}
            break

    return {
        "market_structure": structure,
        "bos_choch": bos,
        "order_block": ob,
        "fvg": fvg
    }

# -----------------------------
# Core function: analyze_5m
# -----------------------------

async def analyze_5m(
    df_5m: pd.DataFrame,
    oi_chain: Optional[pd.DataFrame] = None,
    indicators: Optional[Dict[str, Any]] = None,
    max_tokens: int = 700,
    temperature: float = 0.1
) -> Dict[str, Any]:
    """Call GPT to analyze 5m candles + OI and return structured JSON recommendation.

    This is async and returns a dict parsed from the LLM. If the LLM call fails, a deterministic fallback result
    is returned (with a warning).
    """
    # validate inputs
    if df_5m is None or len(df_5m) < 5:
        raise ValueError("df_5m must be a pandas DataFrame with at least 5 rows")

    # prepare OI summary
    # --- Handle OI input (supports NSE-style dict, DataFrame, or list of dicts) ---
    # oi_summary = {}
    # if oi_chain is not None:
    #     try:
    #         if isinstance(oi_chain, dict) and 'call' in oi_chain and 'put' in oi_chain:
    #             oi_df = nse_dict_to_df(oi_chain)
    #             oi_summary = compute_oi_summary_from_df(oi_df)
    #         elif isinstance(oi_chain, pd.DataFrame):
    #             oi_summary = compute_oi_summary_from_df(oi_chain)
    #         elif isinstance(oi_chain, list):
    #             oi_summary = compute_oi_summary_from_df(pd.DataFrame(oi_chain))
    #         else:
    #             oi_summary = compute_oi_summary_from_df(pd.DataFrame(oi_chain))
    #     except Exception as e:
    #         oi_summary = {"warning": f"oi_summary computation failed: {e}"}

    # Convert pandas dataframes directly to JSON strings for GPT
    oi_json = None
    if oi_chain is not None:
        if isinstance(oi_chain, pd.DataFrame):
            oi_json = oi_chain.tail(100).to_dict('records')  # send latest 100 rows
        elif isinstance(oi_chain, dict):
            try:
                oi_df = nse_dict_to_df(oi_chain)
                oi_json = oi_df.tail(100).to_dict('records')
            except Exception as e:
                oi_json = {"error": f"Failed to convert OI data: {e}"}
        else:
            oi_json = {"warning": "Unrecognized OI format"}

    df_15m, df2 = download_ohlc("^NSEI", period="5d", interval="15m",
                  tz="Asia/Kolkata", session=("09:15", "15:30"),
                  resample="15min", out_prefix="NIFTY50")

    # build prompt payload USER_TEMPLATE_WITH_SL_AND_TARGET_CORRECT_MULTI_TARGET ,USER_TEMPLATE_2 ,USER_TEMPLATE_WITH_LIQUIDITY_SWIP
    user_prompt = USER_TEMPLATE_WITH_LIQUIDITY_SWIP.format(
        oi_raw=json.dumps(oi_json, default=str),
        candles_5m=json.dumps(df_5m.tail(100).to_dict('records'), default=str),
        candles_15m=json.dumps(df_15m.tail(100).to_dict('records'), default=str)
    )
    print("user_prompt")
    print(SYSTEM_PROMPT)
    print(user_prompt)

    # call OpenAI
    if not OPENAI_API:
        # try deterministic fallback
        fallback = basic_smc_detect(df_5m)
        return {"warning": "OPENAI_API_KEY not set; returning deterministic fallback", "fallback": fallback}

    headers = {"Authorization": f"Bearer {OPENAI_API}", "Content-Type": "application/json"}
    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "top_p": 1.0
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            #TODO need to fix this for now manually putting the prompt in GPT
            resp = await client.post(OPENAI_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            content = data['choices'][0]['message']['content']
    except Exception as e:
        # fallback: deterministic SMC
        fallback = basic_smc_detect(df_5m)
        return {"warning": f"LLM call failed: {e}", "fallback": fallback}

    # parse JSON from content (model instructed to return JSON only)
    try:
        parsed = json.loads(content)
    except Exception:
        # try to salvage a JSON object within the text
        s = content
        start = s.find('{')
        end = s.rfind('}')
        if start == -1 or end == -1:
            return {"warning": "Failed to parse JSON from LLM output", "raw": content}
        json_text = s[start:end+1]
        try:
            parsed = json.loads(json_text)
        except Exception as e:
            return {"warning": f"Failed to parse extracted JSON: {e}", "raw": content}

    # attach oi_summary for transparency
    parsed.setdefault('oi_summary_used', "")
    parsed.setdefault('model_raw', content[:2000])
    parsed.setdefault('timestamp_utc', datetime.datetime.utcnow().isoformat())
    return parsed

# -----------------------------
# Synchronous convenience wrapper
# -----------------------------

def analyze_5m_sync(*args, **kwargs) -> Dict[str, Any]:
    """Sync wrapper for analyze_5m. Use in sync contexts.
    Example:
        res = analyze_5m_sync(df_5m, oi_chain, indicators)
    """
    import asyncio
    return asyncio.get_event_loop().run_until_complete(analyze_5m(*args, **kwargs))


# If run as a script, show a quick example using synthetic data
if __name__ == '__main__':
    # quick demo (synthetic)
    # import numpy as np
    # idx = pd.date_range("2025-10-28 09:15", periods=40, freq='5T')
    # price = 22000 + np.cumsum(np.random.normal(0, 5, len(idx)))
    # df5 = pd.DataFrame({
    #     'dt': idx.astype(str),
    #     'open': price,
    #     'high': price + 2,
    #     'low': price - 2,
    #     'close': price,
    #     'volume': 1000
    # })
    df5, df2 = download_ohlc("^NSEI", period="5d", interval="5m",
                              tz="Asia/Kolkata", session=("09:15", "15:30"),
                              resample="5min", out_prefix="NIFTY50")

    expiry_date = "2025-12-16"
    strike = 26000
    # data, exp_used, strike_used = get_nifty_option_at_strike_nse(
    #     strike_price=strike,
    #     expiry=expiry_date,
    #     option_type="both"
    # )



    #chain, expiry_used = get_nifty_option_chain_kite(kite)

    # print("Expiry:", expiry_used)
    # print(chain.head())
    # # no OI for demo
    # out = analyze_5m_sync(df_5m=df5,oi_chain=chain)
    # print(json.dumps(out, indent=2))
