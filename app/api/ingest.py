from fastapi import APIRouter, BackgroundTasks
from app.models.candle import Candle
from app.core.data_fetcher import DataFetcher
from app.core.engine import engine

router = APIRouter()
fetcher = DataFetcher()

@router.post('/ingest/1m')
async def ingest_1m(c: Candle, bg: BackgroundTasks):
    fetcher.push_local_candle(c.dict())
    engine.ingest_1m(c.dict())
    bg.add_task(engine.on_new_candle)
    return {'status': 'ok'}
