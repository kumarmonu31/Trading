import pandas as pd
from kiteconnect import KiteConnect

def chunk_list(lst, size=150):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]

def get_nifty_option_chain_kite(
    kite: KiteConnect,
    expiry=None  # datetime.date or None
):
    # Load instruments
    instruments = pd.DataFrame(kite.instruments("NFO"))

    # Filter NIFTY options
    nifty_opts = instruments[
        (instruments["name"] == "NIFTY") &
        (instruments["segment"] == "NFO-OPT")
    ].copy()

    # Pick nearest expiry if not provided
    if expiry is None:
        expiry = sorted(nifty_opts["expiry"].unique())[0]

    nifty_opts = nifty_opts[nifty_opts["expiry"] == expiry]

    # Build symbols
    symbols = ["NFO:" + ts for ts in nifty_opts["tradingsymbol"].tolist()]

    # Fetch quotes in batches (MANDATORY)
    quotes = {}
    for chunk in chunk_list(symbols, size=150):
        quotes.update(kite.quote(chunk))

    rows = []

    for _, r in nifty_opts.iterrows():
        ts = "NFO:" + r["tradingsymbol"]
        q = quotes.get(ts, {})

        rows.append({
            "Strike": r["strike"],
            "Type": "CE" if r["tradingsymbol"].endswith("CE") else "PE",
            "LTP": q.get("last_price"),
            "OI": q.get("oi"),
            "Volume": q.get("volume"),
            "Bid": q.get("depth", {}).get("buy", [{}])[0].get("price"),
            "Ask": q.get("depth", {}).get("sell", [{}])[0].get("price"),
            "IV": q.get("implied_volatility"),
        })

    option_chain = pd.DataFrame(rows)

    # NSE-style merge
    ce = option_chain[option_chain["Type"] == "CE"]
    pe = option_chain[option_chain["Type"] == "PE"]

    chain = (
        ce.merge(pe, on="Strike", suffixes=("_CE", "_PE"))
          .sort_values("Strike")
          .reset_index(drop=True)
    )

    return chain, expiry