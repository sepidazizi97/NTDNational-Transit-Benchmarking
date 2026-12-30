"""Refresh only the compact official FTA registry, retaining existing file on failure."""
import gzip,json
from gtfs_data import live_registry,DATA
if __name__=='__main__':
    result=live_registry()
    if not result['rows']:raise RuntimeError('Empty registry; existing snapshot retained')
    target=DATA/'gtfs_registry.json.gz';tmp=DATA/'gtfs_registry.tmp'
    with gzip.open(tmp,'wt',encoding='utf-8') as f:json.dump(result,f)
    tmp.replace(target)
    print(f"Saved {len(result['rows'])} records, retrieved {result['retrieved_at']}")
