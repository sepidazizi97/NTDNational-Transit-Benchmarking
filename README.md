# BFT NTD Performance Dashboard — phase 1

Focus: Ben Franklin Transit (NTD ID 00018) only. No paid cloud database, API token, or national dataset download is required. Five tested DOT data endpoints retrieve only BFT records. A small real-data snapshot is included for offline fallback, clearly labeled in the dashboard.

## Run on Windows
Extract this ZIP, open PowerShell in the extracted dashboard folder, then:
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```
Open the local URL printed by Streamlit. For macOS/Linux, use `python3 -m venv .venv` and `.venv/bin/python` instead of the Windows Python path.

## Files
- app.py: Streamlit interface, filters and report tabs.
- ntd.py: BFT-specific API connectors, field mapping, validation, aggregation and derived indicators.
- fetch_snapshot.py: optional manual refresh of the local snapshot; run with the project Python.
- data/bft_snapshot.json: verified BFT-only API responses, with actual retrieval timestamps.
- test_ntd.py: tests for snapshot integrity, aggregation, missing data and duplicate keys.

## Data
Annual Metrics and Operating Expenses by Function: 2022–2025. Agency Information and Vehicle Maintenance: 2025. Service by Mode: annual totals for 2022–2025. The dashboard queries only BFT (including the leading zero in the NTD ID). Nominal dollars are not inflation-adjusted. API data can change; archive the snapshot supporting any research publication.

Mode/service coverage: Bus (DO), Demand Response (DO/PT), Vanpool (DO). NTD cannot be assumed to distinguish CONNECT from Dial-A-Ride within the same mode/service category. No peer index is computed yet, since an external reference population and validated scoring design are necessary.

The dashboard uses in-memory caching for 24 hours; clicking Refresh NTD data clears it. If an endpoint fails, its bundled snapshot is labeled and used without fabricating data. To explicitly update the saved snapshot, run `python fetch_snapshot.py` from the project directory.

## Validation
Run `python -m unittest -v test_ntd.py`. The snapshot was retrieved from the official DOT public API; tests use that snapshot without needing network access.

## GitHub and Streamlit deployment
Suggested repository name: `BFT-NTD-Benchmarking`. Upload the extracted project contents at the repository root (including `data/` and hidden configuration folders). Keep `app.py` and `requirements.txt` at the root.

For Streamlit Community Cloud, select the GitHub repository and branch, set the main file path to `app.py`, and deploy. Use Python 3.12 if choosing a Python version. No secrets or database credentials are needed for the public DOT APIs. The checked-in snapshot is public NTD information, not confidential BFT data. Review your repository and app sharing settings before making them public. This is an independent research prototype, not an official BFT publication.

A GitHub Actions workflow runs the offline data tests on pushes and pull requests.
