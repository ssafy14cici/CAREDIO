import pickle
import redis

# DB 2: buffer
r2 = redis.Redis(host='localhost', port=6379, db=2, decode_responses=False)
print('=== Redis DB2 (buffer) ===')
keys = r2.keys('buffers:*')
print('keys:', keys)
for k in keys:
    print(f'{k.decode()} -> llen: {r2.llen(k)}')

# DB 3: signals window
r3 = redis.Redis(host='localhost', port=6379, db=3, decode_responses=False)
print('\n=== Redis DB3 (signals window) ===')
keys = r3.keys('signals:*')
for k in keys:
    print(f'{k.decode()} -> llen: {r3.llen(k)}')

# DB 4: features
r4 = redis.Redis(host='localhost', port=6379, db=4, decode_responses=False)
print('\n=== Redis DB4 (features) ===')
keys = r4.keys('features:*')
for k in keys:
    llen = r4.llen(k)
    print(f'{k.decode()} -> llen: {llen}')
    items = r4.lrange(k, 0, -1)
    for i, raw in enumerate(items):
        item = pickle.loads(raw)
        print(f'  [{i}] batch_id={item["batch_id"]} n_peaks={item["n_peaks"]}')
