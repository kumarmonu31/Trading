# Prompt pieces (careful: keep concise to save tokens)
SYSTEM_PROMPT = """
You are an expert Nifty50 intraday analyst combining Smart Money Concepts (SMC) and classic indicators.
Given structured 5-minute candle history (and optional 1-minute context), plus option-chain OI data,
analyze if a high-probability scalp trade is available. Use SMC (BOS, CHoCH, Order Blocks, FVG, liquidity),
indicators (EMA, RSI, MACD, ATR, VWAP) and OI (PCR, max OI strikes, ΔOI) to produce a single decision.
Return JSON ONLY following the schema in the user prompt.
"""

USER_TEMPLATE = """
INPUT:
- Indicators: {indicators}
- OI summary: {oi_summary}
- 5m candles (oldest->newest): {candles_5m}

TASK:
1) Detect SMC features on the 5m timeframe (market_structure, BOS/CHoCH, order_blocks, fvg, liquidity zones).
2) Combine SMC features with indicators and OI and decide whether a short-term scalp trade (intraday) is appropriate.
3) If NO trade: set recommendation.action to "WAIT". If YES: provide one recommended trade with:
   - action: BUY_CALL | BUY_PUT | SELL_CALL_SPREAD | SELL_PUT_SPREAD
   - entry_min, entry_max (numeric zone to enter)
   - stop_loss (numeric)
   - target (numeric)
   - confidence (0.0 - 1.0)
   - probability (0 - 100)%
   - notes (optional)
4) Provide 'reason' (brief) and 'rules_used' array (SMC checks & indicator checks).

Return JSON EXACTLY as below (example keys):
{
  "market_structure": "...",
  "smc_summary": {...},
  "recommendation": {"action":"...","entry_min":0.0,"entry_max":0.0,"stop_loss":0.0,"target":0.0,"confidence":0.0,"probability":0.0,"notes":""},
  "reason": "...",
  "rules_used": [...],
  "raw_smc_details": {...}
}
"""

USER_TEMPLATE_2 = """
INPUT:
- Option Chain Data (raw): {oi_raw}
- 5m Candles (oldest->newest): {candles_5m}

TASK:
1) Perform Smart Money Concepts (SMC) analysis on 5-minute data:
   Detect market structure (bullish/bearish), BOS/CHoCH, order blocks, fair value gaps, and liquidity zones.
2) Combine the 5m structure with raw option chain context (OI build-up, IV, strikes, CE/PE ratio, etc.)
   and determine if a short-term scalp opportunity exists Use Technical indicators as well with SMC like EMA,RSI etc.
3) Get the Stike Prices from OI data That I am giving.
4) If NO trade: set recommendation.action to "WAIT".
   If YES: provide one trade setup with:
      - action: BUY_CALL | BUY_PUT | SELL_CALL_SPREAD | SELL_PUT_SPREAD
      - Stike_to_enter
      - Entry_Price
      - Exit_Price
      - entry_min, entry_max (numeric zone)
      - stop_loss (numeric)
      - target (numeric)
      - confidence (0.0–1.0)
      - probability (0–100)
      - notes (optional)
5) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "smc_summary": {{}},
  "recommendation": {{
      "action": "...",
      "entry_min_price": 0.0,
      "entry_max_price": 0.0,
      "stop_loss": 0.0,
      "target": 0.0,
      "confidence": 0.0,
      "probability": 0.0,
      "notes": ""
  }},
  "reason": "...",
  "rules_used": [],
  "raw_smc_details": {{}}
}}
"""

USER_TEMPLATE_3 = USER_TEMPLATE_3 = """
INPUT:
- Option Chain Data (raw): {oi_raw}
- 5m Candles (oldest->newest): {candles_5m}

TASK:
1) Perform Smart Money Concepts (SMC) analysis on 5-minute data:
   - Detect: market structure (bullish/bearish), BOS (Break of Structure), CHoCH (Change of Character), order blocks (OB), fair value gaps (FVG), and liquidity zones.
   - Identify current trend direction and short-term market bias.
   - Mark out recent swing highs/lows, imbalance zones, and unmitigated order blocks.

2) Calculate and interpret technical indicators from candle data:
   - EMA(9), EMA(21), EMA(50): short, medium, and higher timeframe momentum.
   - RSI(14): detect overbought (>70) or oversold (<30) momentum; neutral around 50.
   - MACD(12,26,9): determine bullish or bearish momentum shift; watch for crossovers.
   - ATR(14): measure volatility; filter out trades if ATR is very low (sideways/chop zone).
   - SMA(50): compare current price vs longer-term mean for directional bias.
   - Use EMA crossovers (EMA9>EMA21>EMA50 = bullish, inverse = bearish) as trend confirmation.
   - If price < all EMAs → bearish confirmation; if price > all EMAs → bullish confirmation.

3) Combine indicator confirmation with SMC structure:
   - Confirm structure bias using EMA slope and crossover alignment.
   - RSI & MACD should support direction (e.g., bullish trade only if RSI>50 and MACD>Signal).
   - Reject trades if indicator signals conflict with structure (e.g., CHoCH up but EMA stack bearish).
   - ATR must indicate sufficient volatility (> average of recent 14 bars).

4) Combine SMC + Indicator findings with Option Chain Context:
   - Analyze OI build-up, OI change %, IV, and CE/PE ratios across strikes.
   - Detect option market bias:
     - Strong Call OI increase near current price = resistance/supply zone.
     - Strong Put OI increase = support/demand zone.
     - Rising IV = breakout volatility expectation; falling IV = consolidation.
   - Use nearest strikes with large OI build to detect liquidity magnets and invalidation zones.
   - Adjust trade bias if OI flow contradicts chart structure (Smart Money trap).

5) Multi-timeframe confirmation:
   - Optionally check 15-minute trend (if available) to confirm 5m bias.
   - Penalize confidence if 5m is counter-trend to 15m.

6) Compute a trade confidence score (0–1.0) and probability (0–100) using:
   - Structure clarity (BOS/CHoCH confirmed): +0.3
   - EMA alignment supporting trend: +0.2
   - RSI + MACD confluence: +0.2
   - Option OI + IV alignment: +0.2
   - Volatility (ATR above mean): +0.1
   - Deduct 0.2 if signals conflict or ATR too low.

7) Determine trade setup:
   - If confirmation signals align (structure + indicators + OI context) → generate one trade setup.
   - If not, set recommendation.action = "WAIT".
   - Allowed trade actions: BUY_CALL, BUY_PUT, SELL_CALL_SPREAD, SELL_PUT_SPREAD.

   For valid trade:
     - strike_to_enter (from option chain)
     - entry_min_price, entry_max_price (numeric zone)
     - stop_loss
     - target
     - confidence (0.0–1.0)
     - probability (0–100)
     - notes (optional explanation)

8) Include a market summary:
   - Summarize whether market is trending or consolidating.
   - Identify nearby liquidity pools and OB/FVG zones.
   - Note whether EMAs and RSI indicate momentum strength or exhaustion.
   - Mention if MACD divergence is visible.

9) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "bias": "...",
  "context": {{
    "trend": "...",
    "volatility_state": "...",
    "session": "..."
  }},
  "smc_summary": {{}},
  "technical_indicators": {{
    "EMA_9": 0.0,
    "EMA_21": 0.0,
    "EMA_50": 0.0,
    "RSI_14": 0.0,
    "MACD": 0.0,
    "MACD_Signal": 0.0,
    "ATR_14": 0.0
  }},
  "recommendation": {{
      "action": "...",
      "strike_to_enter": 0,
      "entry_min_price": 0.0,
      "entry_max_price": 0.0,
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
  "raw_smc_details": {{}}
}}
"""



