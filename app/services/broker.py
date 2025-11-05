def place_order(order: dict):
    import datetime, uuid
    return {
        'id': str(uuid.uuid4()),
        'status': 'filled',
        'filled_at': datetime.datetime.utcnow().isoformat(),
        'order': order
    }

paper_broker = type('Paper', (), {'place_order': staticmethod(place_order)})()
