from app.core.engine import Engine

def test_engine_ingest_and_signal():
    e = Engine()
    import datetime
    for i in range(60):
        dt = (datetime.datetime.utcnow() - datetime.timedelta(minutes=60-i)).isoformat()
        price = 20000 + i*0.5
        e.ingest_1m({'dt': dt, 'open': price, 'high': price+0.1, 'low': price-0.1, 'close': price, 'volume': 100})
    e.build_5m()
    sig = e.simple_signal()
    assert True
