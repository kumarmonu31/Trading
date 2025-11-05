import datetime
from collections import deque
from typing import List, Dict, Any, Optional
from app.core.ws import ws_manager
from app.services.broker import paper_broker

def ema_list(series: List[float], n: int) -> List[float]:
    if not series:
        return []
    alpha = 2/(n+1)
    out = [series[0]]
    for p in series[1:]:
        out.append((p - out[-1]) * alpha + out[-1])
    return out

class Engine:
    def __init__(self):
        self._1m = deque(maxlen=2000)
        self._5m = deque(maxlen=500)
        self.positions: List[Dict[str, Any]] = []

    def ingest_1m(self, candle: Dict[str, Any]):
        self._1m.append(candle)

    def build_5m(self):
        if not self._1m:
            return
        buckets = {}
        for c in list(self._1m):
            dt = datetime.datetime.fromisoformat(c['dt'])
            floored = dt - datetime.timedelta(minutes=(dt.minute % 5),
                                              seconds=dt.second,
                                              microseconds=dt.microsecond)
            key = floored.isoformat()
            buckets.setdefault(key, []).append(c)
        out5 = []
        for k in sorted(buckets.keys()):
            items = buckets[k]
            out5.append({
                'dt': k,
                'open': items[0]['open'],
                'high': max(i['high'] for i in items),
                'low': min(i['low'] for i in items),
                'close': items[-1]['close'],
                'volume': sum(i.get('volume', 0) for i in items)
            })
        self._5m.clear()
        for x in out5[-500:]:
            self._5m.append(x)

    def simple_signal(self) -> Optional[Dict[str, Any]]:
        if len(self._5m) < 20 or len(self._1m) < 8:
            return None
        closes5 = [c['close'] for c in self._5m]
        ema20 = ema_list(closes5, 20)[-1]
        ema50 = ema_list(closes5, 50 if len(closes5)>=50 else len(closes5))[-1]
        trend = 'bull' if ema20 > ema50 else 'bear'
        closes1 = [c['close'] for c in self._1m]
        ema8 = ema_list(closes1, 8)
        if len(ema8) < 2:
            return None
        prev = closes1[-2]
        curr = closes1[-1]
        if trend == 'bull' and prev < ema8[-2] and curr > ema8[-1]:
            return {'type': 'BUY_CALL', 'underlying': curr}
        if trend == 'bear' and prev > ema8[-2] and curr < ema8[-1]:
            return {'type': 'BUY_PUT', 'underlying': curr}
        return None

    async def on_new_candle(self):
        self.build_5m()
        sig = self.simple_signal()
        if sig:
            strike = round(sig['underlying'] / 50) * 50
            opt = {'strike': strike, 'type': 'CE' if sig['type']=='BUY_CALL' else 'PE', 'expiry': 'CURRENT_DAY'}
            order = paper_broker.place_order({'option': opt, 'side': 'BUY', 'size': 1})
            self.positions.append(order)
            await ws_manager.broadcast_json({'type': 'signal', 'payload': sig})
            await ws_manager.broadcast_json({'type': 'position', 'payload': order})

engine = Engine()
