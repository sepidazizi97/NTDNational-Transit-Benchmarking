from mb_data import get, snapshot_write
from concurrent.futures import ThreadPoolExecutor
KEYS=['metrics','service','expenses','types','capital','capitaluse','workforce','maintenance','fares','profile','methods','revenue','finances']
def one(k):
    try:
        d=get(k)
        if not d['rows']:raise ValueError('Empty query; retaining previous snapshot')
        snapshot_write(k,d);print(k,len(d['rows']),flush=True);return True
    except Exception as e:print(k,'FAILED',e,flush=True);return False
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=5) as ex:results=list(ex.map(one,KEYS))
    raise SystemExit(0 if all(results) else 1)
