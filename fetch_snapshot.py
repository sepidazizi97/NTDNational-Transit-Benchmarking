"""Optional explicit refresh of the small, local BFT snapshot."""
from concurrent.futures import ThreadPoolExecutor
from ntd import DATASETS, SNAPSHOT, fetch, read_snapshot
import json

def main():
    data = read_snapshot()
    def attempt(key):
        try:
            return key, fetch(key), None
        except Exception as exc:
            return key, None, str(exc)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for key, result, error in pool.map(attempt, DATASETS):
            if error:
                print(f"{key}: FAILED ({error}); retaining previous snapshot if available")
            else:
                data[key] = result
                print(f"{key}: {len(result['rows'])} BFT rows")
    if "metrics" not in data:
        raise SystemExit("No Annual Metrics data available; snapshot not saved")
    SNAPSHOT.parent.mkdir(exist_ok=True)
    temp = SNAPSHOT.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(SNAPSHOT)

if __name__ == "__main__":
    main()
