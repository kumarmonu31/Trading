from pydantic import BaseModel
from typing import Optional

class Candle(BaseModel):
    dt: str        # ISO datetime
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = 0.0
