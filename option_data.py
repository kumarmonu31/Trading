import requests
import pandas as pd
from datetime import datetime, date

from app.Utils.nse_utils import normalize_picks_to_out

NSE_BASE = "https://www.nseindia.com"
OC_URL = NSE_BASE + "/api/option-chain-indices?symbol=NIFTY"

def _to_nse_expiry_str(exp):
    """Accepts 'YYYY-MM-DD', 'DD-MMM-YYYY', datetime/date; returns 'DD-MMM-YYYY'."""
    if isinstance(exp, (datetime, date)):
        return exp.strftime("%d-%b-%Y")
    s = str(exp).strip()
    # Try ISO first
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%d-%b-%Y")
        except ValueError:
            continue
    # Last resort: assume already in NSE style
    return s  # e.g., "28-Aug-2025"

def get_nifty_option_at_strike_nse(
    strike_price: float,
    expiry,
    option_type: str = "both",     # "call", "put", or "both"
    allow_nearest_expiry: bool = False
):
    if option_type not in {"call", "put", "both"}:
        raise ValueError("option_type must be 'call', 'put', or 'both'.")

    # Normalize requested expiry to NSE format
    req_exp_str = _to_nse_expiry_str(expiry)

    # Build a session with headers + initial cookie (NSE requires this)
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.nseindia.com/option-chain"
    })
    sess.get(NSE_BASE, timeout=10)  # seed cookies

    # Fetch option chain JSON
    resp = sess.get(OC_URL, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    records = payload.get("records", {})
    expiries = records.get("expiryDates", [])
    if not expiries:
        raise RuntimeError("No expiries returned by NSE for NIFTY.")

    # Find exact or nearest expiry
    if req_exp_str in expiries:
        chosen_expiry = req_exp_str
        expiry_note = "exact"
    else:
        if not allow_nearest_expiry:
            raise ValueError(
                f"Expiry {req_exp_str} not in NSE list. "
                f"Examples: {expiries[:5]} ... "
                f"(Tip: pass allow_nearest_expiry=True or use 'DD-MMM-YYYY', e.g. '28-Aug-2025')"
            )
        # Pick nearest by date
        def parse_e(s): return datetime.strptime(s, "%d-%b-%Y")
        target_dt = parse_e(req_exp_str)
        chosen_expiry = min(expiries, key=lambda s: abs(parse_e(s) - target_dt))
        expiry_note = f"nearest_to_{req_exp_str}"

    # Filter rows for chosen expiry
    rows = [d for d in records.get("data", []) if d.get("expiryDate") == chosen_expiry]
    if not rows:
        raise RuntimeError(f"No strike rows found for expiry {chosen_expiry}.")

    # Pick exact/nearest strike inside that expiry
    # strikes = [r["strikePrice"] for r in rows]
    # nearest_strike = min(strikes, key=lambda x: abs(x - float(strike_price)))
    # pick = [r for r in rows if r["strikePrice"] == nearest_strike][0]

    strikes = sorted([r["strikePrice"] for r in rows])
    strike_price = float(strike_price)

    # Find the nearest strike
    nearest_strike = min(strikes, key=lambda x: abs(x - strike_price))

    # Get index of the nearest strike
    idx = strikes.index(nearest_strike)

    # Pick 5 below and 5 above (total 10, including nearest)
    start = max(0, idx - 5)
    end = min(len(strikes), idx + 6)  # +6 because slicing is exclusive

    selected_strikes = strikes[start:end]

    # Filter rows matching these strikes
    picks = [r for r in rows if r["strikePrice"] in selected_strikes]

    out =  normalize_picks_to_out(picks=picks,
    option_type=option_type,
    expiry_note=expiry_note,
    strike_price=strike_price,
    nearest_strike=nearest_strike)

    return out, chosen_expiry, nearest_strike


def pretty_print_option(option_df, side):
    if option_df is None or option_df.empty:
        print(f"{side.upper()} option: not available")
        return

    cols = [
        "strikePrice", "expiryDate", "lastPrice", "bidprice", "askPrice",
        "totalTradedVolume", "openInterest", "impliedVolatility",
        "expiry_note", "strike_match_note"
    ]
    # Keep only available columns
    cols = [c for c in cols if c in option_df.columns]
    display_df = option_df[cols].copy()
    print(f"\n{side.upper()} Option:\n")
    print(display_df.to_string(index=False))


# expiry_date = "2025-08-28"
# strike = 24800
#
# data, exp_used, strike_used = get_nifty_option_at_strike_nse(
#     strike_price=strike,
#     expiry=expiry_date,
#     option_type="both"
# )
#
# print("Expiry used:", exp_used, "| Strike used:", strike_used)
#
# pretty_print_option(data.get("call"), "call")
# pretty_print_option(data.get("put"), "put")

