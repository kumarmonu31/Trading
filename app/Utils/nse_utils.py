import pandas as pd
# -----------------------------
# Convert NSE-style OI dict to DataFrame
# -----------------------------
import pandas as pd

# def nse_dict_to_df(data: dict) -> pd.DataFrame:
#     """
#     Convert NSE option-chain dict (where each key 'call'/'put' contains
#     a list of column names followed by a data row array-like structure)
#     into a standardized pandas DataFrame.
#     """
#     if not isinstance(data, dict) or 'call' not in data or 'put' not in data:
#         raise ValueError("Invalid NSE OI structure: expected keys 'call' and 'put'")
#
#     dfs = []
#
#     for key, opt_type in [('call', 'CE'), ('put', 'PE')]:
#         raw = data[key]
#
#         # --- Step 1: Extract columns ---
#         if isinstance(raw, list) and len(raw) >= 2:
#             columns = raw[0]  # column names list
#             rows = raw[1:]    # subsequent rows or a single row
#
#             # If rows contain a pandas-like representation, flatten it
#             records = []
#             for r in rows:
#                 # Some NSE scrapers return Series-like objects; handle them
#                 if hasattr(r, "values"):
#                     records.append(list(r.values))
#                 elif isinstance(r, pd.Series):
#                     records.append(r.tolist())
#                 elif isinstance(r, (list, tuple)):
#                     records.append(list(r))
#                 elif isinstance(r, str):
#                     # Try to split string representations
#                     tokens = [x for x in r.strip().split() if x]
#                     # crude cleanup: if numeric columns mismatch, skip
#                     if len(tokens) == len(columns):
#                         records.append(tokens)
#                 else:
#                     try:
#                         records.append(list(r))
#                     except Exception:
#                         pass
#
#             df = pd.DataFrame(records, columns=columns)
#             df['type'] = opt_type
#             dfs.append(df)
#         else:
#             raise ValueError(f"Invalid structure under key '{key}' — expected [columns, row_data] list.")
#
#     # Combine call & put data
#     df = pd.concat(dfs, ignore_index=True)
#
#     # Normalize column names for OI summary compatibility
#     rename_map = {
#         'strikePrice': 'strike',
#         'openInterest': 'oi',
#         'changeinOpenInterest': 'change_oi',
#         'bidprice': 'bid',
#         'askPrice': 'ask'
#     }
#     df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
#
#     # Try numeric conversion for core metrics
#     for col in ['strike', 'oi', 'change_oi', 'bid', 'ask', 'lastPrice']:
#         if col in df.columns:
#             df[col] = pd.to_numeric(df[col], errors='coerce')
#
#     return df

import pandas as pd
from typing import Any, Dict, List, Sequence
import numpy as np

def _to_list_like(r: Any) -> List:
    """Normalize a row-like value to a plain python list (if possible)."""
    if r is None:
        return []
    if isinstance(r, pd.Series):
        return r.tolist()
    if isinstance(r, np.ndarray):
        return r.tolist()
    if isinstance(r, (list, tuple)):
        return list(r)
    if isinstance(r, str):
        tokens = [t for t in r.strip().split() if t]
        return tokens
    try:
        return list(r)
    except Exception:
        return []

def nse_dict_to_df(data: Dict[str, Any]) -> pd.DataFrame:
    """
    Convert NSE option-chain dict (keys 'call' and 'put') into a standardized DataFrame.

    Supported raw formats under each key:
      - list/tuple: [columns_list, row1, row2, ...]  (row may be list/tuple/np.ndarray/Series/str)
      - pandas.DataFrame: a DataFrame containing the data directly
    """
    if not isinstance(data, dict) or 'call' not in data or 'put' not in data:
        raise ValueError("Invalid NSE OI structure: expected keys 'call' and 'put'")

    dfs = []
    for key, opt_type in [('call', 'CE'), ('put', 'PE')]:
        raw = data[key]

        # If raw is already a pandas DataFrame -> use its columns & rows directly
        if isinstance(raw, pd.DataFrame):
            columns = list(raw.columns)
            rows = raw.values.tolist()  # list of lists / numpy -> handled below
        else:
            # Validate raw structure for sequence/list form
            if not isinstance(raw, Sequence) or len(raw) < 2:
                raise ValueError(f"Invalid structure under key '{key}' — expected [columns, row_data] list or a DataFrame.")
            columns = list(raw[0])
            rows = raw[1:]

        records = []
        for r in rows:
            row_list = _to_list_like(r)
            if not row_list:
                continue

            # Remove leading index token if present (row length == cols + 1 and first token looks integer-like)
            if len(row_list) == len(columns) + 1:
                first = row_list[0]
                try:
                    int(first)
                    row_list = row_list[1:]
                except Exception:
                    pass

            # Accept exact match, otherwise try tolerant handling
            if len(row_list) == len(columns):
                records.append(row_list)
            else:
                if len(row_list) > len(columns):
                    # If extra tokens, take last len(columns) tokens (often removes a prepended index)
                    records.append(row_list[-len(columns):])
                else:
                    # Fewer tokens: pad with None
                    padded = row_list + [None] * (len(columns) - len(row_list))
                    records.append(padded)

        # Build DataFrame for this side
        if records:
            df_side = pd.DataFrame(records, columns=columns)
        else:
            df_side = pd.DataFrame(columns=columns)

        df_side['type'] = opt_type
        dfs.append(df_side)

    # combine
    df = pd.concat(dfs, ignore_index=True, sort=False)

    # rename for compatibility
    rename_map = {
        'strikePrice': 'strike',
        'openInterest': 'oi',
        'changeinOpenInterest': 'change_oi',
        'bidprice': 'bid',
        'askPrice': 'ask'
    }
    present_renames = {k: v for k, v in rename_map.items() if k in df.columns}
    if present_renames:
        df = df.rename(columns=present_renames)

    # numeric conversion for core metrics
    numeric_cols = ['strike', 'oi', 'change_oi', 'bid', 'ask', 'lastPrice', 'totalTradedVolume']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    # ensure expiry_note and strike_match_note exist
    if 'expiry_note' not in df.columns:
        df['expiry_note'] = df.get('expiry_note', pd.NA)
    if 'strike_match_note' not in df.columns:
        df['strike_match_note'] = df.get('strike_match_note', pd.NA)

    return df



def normalize_picks_to_out(picks, option_type="both", expiry_note=None, strike_price=None, nearest_strike=None):
    """
    Normalizes a list of option picks (each containing CE/PE data)
    into Pandas DataFrames for 'call' and 'put'.
    Adds expiry and strike match notes for clarity.
    """

    ce_rows = []
    pe_rows = []

    # Collect all CE / PE records from picks
    for pick in picks:
        # CE (Call) side
        if option_type in {"call", "both"} and "CE" in pick and pick["CE"] is not None:
            val = pick["CE"]
            if isinstance(val, list):
                ce_rows.extend(val)
            elif isinstance(val, dict):
                ce_rows.append(val)

        # PE (Put) side
        if option_type in {"put", "both"} and "PE" in pick and pick["PE"] is not None:
            val = pick["PE"]
            if isinstance(val, list):
                pe_rows.extend(val)
            elif isinstance(val, dict):
                pe_rows.append(val)

    # Build output dict
    out = {}

    if ce_rows:
        out["call"] = pd.json_normalize(ce_rows)
        if "strikePrice" in out["call"].columns:
            out["call"] = out["call"].sort_values("strikePrice").reset_index(drop=True)

    if pe_rows:
        out["put"] = pd.json_normalize(pe_rows)
        if "strikePrice" in out["put"].columns:
            out["put"] = out["put"].sort_values("strikePrice").reset_index(drop=True)

    # Annotate with notes
    for side in list(out):
        out[side]["expiry_note"] = expiry_note
        out[side]["strike_match_note"] = (
            "exact" if nearest_strike == float(strike_price)
            else f"nearest_to_{strike_price}"
        )

    return out



