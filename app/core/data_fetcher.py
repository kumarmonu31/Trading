import datetime
from typing import List, Dict, Any

class DataFetcher:
    """Encapsulates data IO. Replace internals with your real feed."""

    def __init__(self):
        self.cache_1m: List[Dict[str, Any]] = []

    def push_local_candle(self, candle: Dict[str, Any]):
        self.cache_1m.append(candle)
        if len(self.cache_1m) > 5000:
            self.cache_1m.pop(0)

    def get_recent_1m(self, n: int = 500):
        return self.cache_1m[-n:]

    def load_from_csv(self, path: str):
        import pandas as pd
        df = pd.read_csv(path, parse_dates=['dt'])
        for _, r in df.iterrows():
            candle = {
                'dt': r['dt'].isoformat(),
                'open': float(r['open']),
                'high': float(r['high']),
                'low': float(r['low']),
                'close': float(r['close']),
                'volume': float(r.get('volume', 0))
            }
            self.push_local_candle(candle)
