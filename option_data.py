import requests
import pandas as pd
from datetime import datetime, date

from app.Utils.nse_utils import normalize_picks_to_out

NSE_BASE = "https://www.nseindia.com"
OC_URL = NSE_BASE + "/api/option-chain-indices?symbol=NIFTY"
BANKNIFTY_OC_URL = NSE_BASE + "/api/option-chain-indices?symbol=BANKNIFTY"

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
    allow_nearest_expiry: bool = False,
    which_one = "NIFTY"
):
    if option_type not in {"call", "put", "both"}:
        raise ValueError("option_type must be 'call', 'put', or 'both'.")

    # Normalize requested expiry to NSE format
    req_exp_str = _to_nse_expiry_str(expiry)

    # Build a session with headers + initial cookie (NSE requires this)
    sess = requests.Session()
    (sess.headers
    .update({'accept': 'application/json, text/javascript, */*; q=0.01',
        'accept-encoding': 'gzip, deflate, br, zstd',
        'accept-language': 'en-US,en;q=0.9',
        'referer': 'https://www.nseindia.com/get-quote/optionchain/NIFTY/NIFTY-50',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
        'cookie': '_ga=GA1.1.1450088304.1755976570; RT="z=1&dm=nseindia.com&si=66ffe849-6e85-4f8d-a173-a4b813421f77&ss=mj0ydj74&sl=0&se=8c&tt=0&bcn=%2F%2F684d0d48.akstat.io%2F&hd=fu7t"; AKA_A2=A; _abck=7936C13E509316C53393CC1F029B62B9~0~YAAQJDYauFGeaauaAQAAe60RIA8CEWNhFDZ6DtowI/KIrtSl2KgOp/AHMvvf98+OT3Ge6Zjewvi7dp11WL6ikP1fwldquHeafcldcfJKDDJlpEUQVo4yAeplqSn9wU9Q34MLUuxgwbIT3cydrQnybUyWp3u5WDqN6keaP6DM97uAQjfdao9tUx1l3vPvJlKYcvoMA9KxjK4NFDAtGGGJZNxxzK/PM+EIaaM1+tbFDGcQxlitkoN/TGABFCCKwIvD3P78pCtahpe7HCaheI10BwQhoY4VIqFq7ZCTgqHcaNPEa5g4fnfZtXpxbB9TEQB2CpvEaGTLOr7NPxb0plcCxUfjYYnz99LzAY7/5K6S5bpKPnG/hylMdlpzFvBJxLfw5kiHYHW5zqwKVcfxzoZw3yQWrlg8ixLVeKJcb81c1VwYXU9aSBvppgoF2N2ovVDyyKK/SN3l09rgwEsjXOkceHlFRqnRxarVxOxYP1N7Lh6zcxms/PQyYvetcZFc7IF7GEP43hvLB28RjcJ1/ucKwMPpGC/ZdFoqhRG2FQVgby2uRE7ES1ukK7vFmV5/1g87MRmbgSSt9Epc5BvuJp5vQgfpL0NYkr/Ku9tJxMZ82mmxq2h+jjzrgO0KJX/T6dm0RFl9~-1~-1~-1~AAQAAAAE%2f%2f%2f%2f%2fzldHQhphmP7JUPPTQVYXf51t81dalty6iRWGDdXs6KkzWlJ%2fY5JLyNiTcfPtpsJN63S2aZLb6jeBnvrOMkhN3aPqvcqCqneZyHj~-1; browse-url=%2Fnext-assets%2Fjavascript%2Fbootstrap.bundle.min.js.map; bm_mi=7AE3FE70CD93847841FCA22D79C129CF~YAAQDjYauD6VBAabAQAAehUSIB5SWYaX+c/9sf0lD6vrQqI4Et5vuM/7t1hocTELcpIduBtKAFzu31iED8ESj01vybJB1+QReMqYEIa5fnUO4jXkBOcl5YYBaOwm5vOiPLmoksRBCuPS6RwhgrN19Nj/9gLJrg/idaMJFdZ41bUHv/CcFPpCN9j4mxSJBdA1PlUR6Du1DydOwP0lMgMZ4QAUsl0XM/qECDB9xX+6LXzV2t0nSx+8kJsTZ3r0+G4BKXv9daIjTtQ0xObOBunLYL0jEapPPZOss/17W9N9LCUWKLBB49LvIWnB0cLnGoauTlgAQMXZEN4m8hH9zDQgDpm088cCmqDjEvoAc/djEMZ1WZU=~1; bm_sz=9E10BBB8FB3C03E9A620D054553CBD11~YAAQDjYauECVBAabAQAAehUSIB74orpLMjrqctQucmTxN/pGd5WevUHUg4loctBvqDn+97BjPu1P0bbqsyzWmgO7LXIwryQNUSxfN2r2FWrkx4sOSMMEzrPhp2ylCk1SHhxBvJ4HquWiEfEwhoga7ZNULD5W9Pnia/9nfuUJKjf/76tdlNVIfebmSyEgILeLE+jDc4DdRcN6MBU2nhMkHy+UAiuSZclGOrIaBcuRjkCxrH2Ydd0tcThrxCCIxYEM2Y7MCPLjoL+f2atvVkfpYM4FaqW+CVTf3DNcWELWleCEoX+Oob/81E2of2gefYEiEBo7ZxdiEltTF0UddGOJjseN8QfrknSPO7S6du8n5r3V6GwKIOTYMm7eWjbX0lXEOfvHv+mOyeQ5YPmPrYubVWR0UwxlZHYY0w==~4403505~3488053; _ga_87M7PJ3R97=GS2.1.s1765769589$o7$g1$t1765769615$j34$l0$h0; ak_bmsc=891BEC0DA0A75E519925D9D5CF98367C~000000000000000000000000000000~YAAQDjYauHCVBAabAQAAfRcSIB7rJWIvcp6UC7b47We3PX/T+FwhkYvUykrKykciFgVV7SszD5m6/0xO5KTII1WGpRKDXZX1sbkpKNCAAHwuJGQ52IEFwg5ZCOWVCETAZI0n6i6rcsy9lxVc0KgS0VsqvlrwirEYZ3LSaLi5GFT88ulpmR4oErVk01v3aEQukV72fj4dNO/Wzm3aViwsD+XXoBHHaclHlHewUfXfvUHWS5t1fCQuGNpD2nRH4a0CPXbfkhhvk93TmkVm33lCRu3IQiTPy+QrG/3ZwQ+athRSIS4Wewp9YclXWj5Jm+YVaTNaOOqKvG9XNNmUyqD2hdP+Nm9uAs+sPLa0X76fCJmofvBdfbgFQ+GbupP9MGQe5XxMBOfsSyFrApIBANjgawQBxlRBtUSojv9YVpzmjcg3R/ormmFvbo4Z0IAAt3Pmef0bAMa8wGqouGxPtkgm+Lj3zxHrh94zFSLHEBLSiNzlBJWaGaqbcES7ed3gm8wLWIrvgzmUJwOx7rxe7OWUyDz1fFMzB2+lXo9bGCA=; bm_sv=6C11424AAC708D75821C378BDF39AE6E~YAAQDjYauHGVBAabAQAAgxcSIB7a9C9pzHYhP9BG3h7hWNQYAKqjKp8WmJ/N5zqHlWBywm2uS8Fv4njLnBXjRzOk3j332gJMTww1VcuID33BYqN+wHsPy0cvPuTRwG9qGDxw+pYW3kHGnWHEuHsp8Vef8m+Fe0hR7MrjubJ06Y20H5VNkoq9YgMcX1tYOXceu9VJNeFlL0kjN3JkS5GdvlixG6vtu+AC/HPTUOc/mX0vKBEu7iLF4pNAprH9yp2lBa2A~1'
    }))
    sess.get(NSE_BASE, timeout=10)  # seed cookies

    # Fetch option chain JSON
    if "bank" in which_one :
        resp = sess.get(BANKNIFTY_OC_URL, timeout=15)
    else:
        resp = sess.get(OC_URL, timeout=15)
        print("Status:", resp.status_code)
        print("Headers:", resp.headers)
        print("First 400 chars of body:", resp.text[:400])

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

