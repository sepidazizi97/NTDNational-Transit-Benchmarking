from mb_data import *
from concurrent.futures import ThreadPoolExecutor
def one(k):
    try:
        d=get(k);snapshot_write(k,d);print(k,len(d["rows"]),flush=True)
    except Exception as e:print(k,"FAILED",e,flush=True)
if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=5) as ex:list(ex.map(one,["metrics","service","expenses","workforce","maintenance"]))
