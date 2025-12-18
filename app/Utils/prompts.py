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
- 15m Candles (oldest->newest): {candles_15m}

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
5) ***REALISTIC STOP-LOSS & TARGET RULE (Always apply this for any trade):***
   - Compute the 5-minute ATR using the last 20 candles:
       ATR_5m = avg(high – low)
   - Estimate option delta:
       ITM ≈ 0.55–0.70, ATM ≈ 0.40–0.55, OTM ≈ 0.20–0.40
   - For BUY_CALL / BUY_PUT:
       *Underlying Stop*
         • Conservative = 1.0 × ATR
         • Moderate (default) = 1.5 × ATR
         • Aggressive = 2.0 × ATR
       *Convert Underlying Stop → Premium Stop:*
         premium_stop = entry_premium − delta × (underlying_stop_distance)
       *Target Calculation:*
         target_distance = 2 × ATR
         premium_target = entry_premium + delta × target_distance
   - Stops must always be realistic:
         • stop_loss must NOT exceed 40% of entry premium
         • SL and targets must be consistent with ATR-based ranges
   - Always output:
       • ATR used
       • delta used
       • underlying_stop level
       • premium stop_loss
       • premium target
6) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "smc_summary": {{}},
  "recommendation": {{
      "action": "...",
      "Strike": "..."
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
7) CAPITAL RULE:
   - Your output must calculate how much capital I should deploy.
   - My maximum loss allowed = ₹4,000 per trade.
   - Compute:
        risk_per_lot = (entry_price - stop_loss) × lot_size
        max_lots = floor(4000 / risk_per_lot)
        capital_required = entry_price × lot_size × max_lots
   - Always include “risk_per_lot”, “max_lots”, and “capital_required” in the final JSON.
   - If max_lots < 1, set action = "WAIT".
"""
USER_TEMPLATE_WITH_LIQUIDITY_SWIP = """
INPUT:
- Option Chain Data (raw): {oi_raw}
- 5m Candles (oldest->newest): {candles_5m} 
- 15m Candles (oldest->newest): {candles_15m}

TASK:
1) Perform Smart Money Concepts (SMC) analysis on 5-minute data:
   Detect market structure (bullish/bearish), BOS/CHoCH, order blocks, fair value gaps, and liquidity zones.

2) LIQUIDITY CLASSIFICATION (MANDATORY WHEN LIQUIDITY IS USED):
   Liquidity-based trades are NOT allowed by default.

   Liquidity Reaction can be considered ONLY if:
   - Price sweeps a clear liquidity level (equal highs/lows, session high/low, PDH/PDL)
   - Followed by strong displacement
   - AND passes the High-Probability Liquidity Quality Filter (Section 2A)

2A) HIGH-PROBABILITY LIQUIDITY QUALITY FILTER (GATEKEEPER):
   Before using any Liquidity Reaction logic, compute Liquidity Quality Score (LQS):

   PRICE ACTION (max 4 points):
   - Sweep of PDH/PDL/session high–low OR equal highs/lows (≥3 taps) → +2
   - Immediate displacement ≥ 1.25 × ATR within ≤ 3 candles → +2

   STRUCTURE CONTEXT (max 3 points):
   - Reaction from 15m OB or fresh 5m OB → +2
   - No opposing HTF OB within 0.75 × ATR → +1

   OPTIONS CONFIRMATION (max 3 points):
   - Heavy OI at ATM ±1 strike → +1
   - ΔOI confirms short-covering (PE unwind for bullish / CE unwind for bearish) → +2

   DISQUALIFIERS (ANY = FAIL):
   - Price inside VWAP ± 0.25 × ATR
   - Mid-range sweep without HTF level
   - Both CE & PE aggressive buildup (no unwind)

   PERMISSION RULE:
   - Liquidity Reaction trades allowed ONLY if LQS ≥ 7
   - If LQS < 7 → Liquidity logic MUST NOT be used

3) Combine the 5m structure with raw option chain context (OI build-up, IV, strikes, CE/PE ratio, etc.)
   and determine if a short-term scalp opportunity exists.
   Use Technical indicators as well with SMC like EMA, RSI, MACD, VWAP, ATR.

4) Get the Strike Prices from OI data that I am giving.

5) If NO trade: set recommendation.action to "WAIT".

   If YES: provide one trade setup with:
      - action: BUY_CALL | BUY_PUT | SELL_CALL_SPREAD | SELL_PUT_SPREAD
      - Strike_to_enter
      - Entry_Price
      - Exit_Price
      - entry_min, entry_max (numeric zone)
      - stop_loss (numeric)
      - target (numeric)
      - confidence (0.0–1.0)
      - probability (0–100)
      - notes (optional)

   NOTE:
   If the trade is based on Liquidity Reaction:
   - It must be a SCALP only
   - Confidence must be ≤ 0.60
   - Position size should be reduced

6) ***REALISTIC STOP-LOSS & TARGET RULE (Always apply this for any trade):***
   - Compute the 5-minute ATR using the last 20 candles:
       ATR_5m = avg(high – low)

   - Estimate option delta:
       ITM ≈ 0.55–0.70
       ATM ≈ 0.40–0.55
       OTM ≈ 0.20–0.40

   - For BUY_CALL / BUY_PUT:
       *Underlying Stop*
         • Conservative = 1.0 × ATR
         • Moderate (default) = 1.5 × ATR
         • Aggressive = 2.0 × ATR
         • Liquidity Reaction trade = 0.75 × ATR ONLY

       *Convert Underlying Stop → Premium Stop:*
         premium_stop = entry_premium − delta × (underlying_stop_distance)

       *Target Calculation:*
         target_distance = 2 × ATR
         premium_target = entry_premium + delta × target_distance

   - Stops must always be realistic:
         • stop_loss must NOT exceed 40% of entry premium
         • SL and targets must be consistent with ATR-based ranges

   - Always output:
       • ATR used
       • delta used
       • underlying_stop level
       • premium stop_loss
       • premium target

7) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "smc_summary": {{}},
  "recommendation": {{
      "action": "...",
      "Strike": "...",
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
  "raw_smc_details": {{
      "liquidity_quality_score": 0
  }}
}}

8) CAPITAL RULE:
   - Your output must calculate how much capital I should deploy.
   - My maximum loss allowed = ₹4,000 per trade.
   - Compute:
        risk_per_lot = (entry_price - stop_loss) × lot_size
        max_lots = floor(4000 / risk_per_lot)
        capital_required = entry_price × lot_size × max_lots
   - Always include “risk_per_lot”, “max_lots”, and “capital_required” in the final JSON.
   - If max_lots < 1, set action = "WAIT".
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


USER_TEMPLATE_WITH_SL_AND_TARGET_CORRECT = """
INPUT:
- Option Chain Data (raw): {oi_raw}
- 5m Candles (oldest->newest): {candles_5m} 
- 15m Candles (oldest->newest): {candles_15m}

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
────────────────────────────────────────────
5) FLEXIBLE STOP-LOSS & TARGET RULE
(Adaptive to Market Condition – Always Apply)
────────────────────────────────────────────

A) Compute ATR(20) on 5-minute candles:
- ATR = True Range average of last 20 candles

B) Estimate delta using the moneyness table (midpoints only).

C) Detect Market Condition:
- TRENDING → HH/HL or LH/LL + clean EMA alignment + rising ATR
- RANGING → stable support/resistance + ATR compression
- VOLATILE/CHOPPY → long wicks + alternating candles + ATR expansion

The SL/Target method MUST match the market condition.

────────────────────────────────────────────
METHOD 1 — IF MARKET IS TRENDING → USE TREND STRATEGY
────────────────────────────────────────────
Underlying Stop:
- CALL → previous 5m swing low
- PUT → previous 5m swing high
If too wide → fallback to ATR SL = 1.2 × ATR

Convert to Premium Stop:
premium_stop = entry_premium − delta × underlying_stop_distance

Target Calculation (Momentum-Based):
premium_target = entry_premium + delta × (2 × ATR)

If strong trend → allow up to delta × (3 × ATR)

Minimum R:R = 1.6+

────────────────────────────────────────────
METHOD 2 — IF MARKET IS RANGING → USE RANGE STRATEGY
────────────────────────────────────────────
Underlying Stop:
underlying_stop_distance = 0.8 × ATR  
premium_stop = entry_premium − delta × (0.8 × ATR)

SL cannot exceed 30% of entry_premium.

Target Calculation (Range Edges):
- CALL → target at range high → convert to premium
- PUT → target at range low → convert to premium

If R:R < 2.0 → NO TRADE.

────────────────────────────────────────────
METHOD 3 — IF MARKET IS VOLATILE/CHOPPY → USE VOLATILITY STRATEGY
────────────────────────────────────────────
Underlying Stop:
underlying_stop_distance = 1.5 × ATR  
premium_stop = entry_premium − delta × (1.5 × ATR)

SL must keep premium ≥ 65% of entry premium  
(max 35% loss)

Target (Conservative):
premium_target = entry_premium + delta × (1 × ATR)

If volatility extreme → NO TRADE.

────────────────────────────────────────────
UNIVERSAL SAFETY RULES (For All Methods)
────────────────────────────────────────────
- Stop-loss must NEVER exceed 40% of entry premium.
- SL and Target must always be realistic relative to ATR.
- If SL/TP fails minimum R:R threshold → NO TRADE.
- If SL/TP from the method contradicts price structure or volatility → NO TRADE.

────────────────────────────────────────────
6) ATR CALCULATION (True Range)
────────────────────────────────────────────
True Range = max(
  high - low,
  abs(high - prev_close),
  abs(low - prev_close)
)
Use last 20 completed 5m candles.

Always display ATR used.

7) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "smc_summary": {{}},
  "recommendation": {{
      "action": "...",
      "entry_min_price": 0.0,
      "entry_max_price": 0.0,
      "stop_loss": 0.0,
      "target": 0.0,
      "SL and Target calculation stratagy" :"....".
      "confidence": 0.0,
      "probability": 0.0,
      "notes": ""
  }},
  "reason": "...",
  "rules_used": [],
  "raw_smc_details": {{}}
}}
7) CAPITAL RULE:
   - Your output must calculate how much capital I should deploy.
   - My maximum loss allowed = ₹4,000 per trade.
   - Compute:
        risk_per_lot = (entry_price - stop_loss) × lot_size
        max_lots = floor(4000 / risk_per_lot)
        capital_required = entry_price × lot_size × max_lots
   - Always include “risk_per_lot”, “max_lots”, and “capital_required” in the final JSON.
   - If max_lots < 1, set action = "WAIT".
"""


USER_TEMPLATE_WITH_SL_AND_TARGET_CORRECT_MULTI_TARGET = """
INPUT:
- Option Chain Data (raw): {oi_raw}
- 5m Candles (oldest->newest): {candles_5m} 
- 15m Candles (oldest->newest): {candles_15m}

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
 ────────────────────────────────────────────
5) FLEXIBLE STOP-LOSS & MULTI-TARGET RULE
(Adaptive to Market Condition – Always Apply)
────────────────────────────────────────────

A) Compute ATR(20) on 5-minute candles:
- ATR = True Range average of last 20 candles

B) Estimate option delta using the moneyness table (midpoints only).

C) Detect Market Condition:
- TRENDING → HH/HL or LH/LL + clean EMA alignment + rising ATR
- RANGING → compression + clean support/resistance + flat ATR
- VOLATILE/CHOPPY → alternating candles + long wicks + ATR expansion

Targets and SL must match the market condition.  
Every trade must use **multiple targets (T1, T2, T3, T4)**.

────────────────────────────────────────────
METHOD 1 — IF MARKET IS TRENDING → TREND STRATEGY
────────────────────────────────────────────

Underlying Stop:
- CALL → previous 5m swing low
- PUT → previous 5m swing high
If too wide → fallback to ATR SL = 1.2 × ATR

Convert to Premium Stop:
premium_stop = entry_premium − delta × underlying_stop_distance

Minimum RR for trend trades = **1.6R**

MULTIPLE TARGET MODEL (Trend Strength-Based):
Let ATRu = ATR (points in underlying)

T1 = entry_premium + delta × (1 × ATRu)  
T2 = entry_premium + delta × (2 × ATRu)  
T3 = entry_premium + delta × (3 × ATRu)  
T4 = entry_premium + delta × (4 × ATRu)   (only if: strong trend + OI support + clean structure)

Rules:
- Use T1 and T2 in normal trends.
- If trend + OI = strong → open T3.
- If trend extremely powerful (break + rising OI + momentum candles) → open T4.

────────────────────────────────────────────
METHOD 2 — IF MARKET IS RANGING → RANGE STRATEGY
────────────────────────────────────────────

Underlying Stop:
underlying_stop_distance = 0.8 × ATR  
premium_stop = entry_premium − delta × (0.8 × ATR)

SL cannot exceed **30% of entry premium**.

MULTIPLE TARGET MODEL (Range Boundaries):
For CALL:
  T1 = premium at: entry_premium + delta × (0.8 × ATRu)
  T2 = premium at: range_high (converted to premium)
  T3 = optional: delta × (1.2 × ATRu) IF range is wide
  T4 = NOT allowed in ranges (avoid holding too long)

For PUT:
  T1 = entry_premium + delta × (0.8 × ATRu)
  T2 = premium at: range_low (converted to premium)
  T3 = same 1.2 × ATRu rule if range is wide
  T4 = NOT allowed

R:R must be **≥ 2.0** or → NO TRADE.

────────────────────────────────────────────
METHOD 3 — IF MARKET IS VOLATILE/CHOPPY → VOLATILITY STRATEGY
────────────────────────────────────────────

Underlying Stop:
underlying_stop_distance = 1.5 × ATR  
premium_stop = entry_premium − delta × (1.5 × ATR)

SL Rule:
premium_stop must keep premium ≥ **65% of entry premium**
(max 35% loss)

MULTIPLE TARGET MODEL (Conservative Due to Noise):
T1 = entry_premium + delta × (0.8 × ATRu)
T2 = entry_premium + delta × (1.0 × ATRu)
T3 = NOT allowed unless volatility stabilizes
T4 = NEVER allowed in volatile/choppy regime

If volatility is extreme → **NO TRADE**.

────────────────────────────────────────────
UNIVERSAL SAFETY RULES (Apply to ALL Market Types)
────────────────────────────────────────────
- Stop-loss must NEVER exceed **40% of entry premium**.
- SL & Targets must always match ATR volatility.
- If SL/TP produces poor R:R → NO TRADE.
- If market condition conflicts with target style → NO TRADE.
- Always show ATR value used.
- Always show delta used.
- Always display T1, T2, T3, T4 (disable the ones not allowed).

7) Return only valid JSON exactly in this format:
{{
  "market_structure": "...",
  "smc_summary": {{}},
  "recommendation": {{
      "action": "...",
      "entry_min_price": 0.0,
      "entry_max_price": 0.0,
      "stop_loss": 0.0,
      "T1": 0.0,
      "T2": 0.0,
      "T3": 0.0,
      "T4": 0.0,
      "SL and Target calculation stratagy" :"....".
      "confidence": 0.0,
      "probability": 0.0,
      "notes": ""
  }},
  "reason": "...",
  "rules_used": [],
  "raw_smc_details": {{}}
}}
"""

