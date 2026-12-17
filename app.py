"""BFT | National Transit Database performance dashboard, phase 1."""
import pandas as pd
import streamlit as st
from ntd import (DATASETS, NTD_ID, RAW, RATIOS, KEY, fetch, read_snapshot,
                 prepare_metrics, summarize, quality_table, questionable)

st.set_page_config(page_title="BFT | NTD Performance", page_icon="🚌", layout="wide")

@st.cache_data(ttl=86400, show_spinner=False)
def load_data():
    from concurrent.futures import ThreadPoolExecutor
    snapshots = read_snapshot()
    def get(key):
        try:
            return key, fetch(key), "API", ""
        except Exception as exc:
            return key, snapshots.get(key), "Bundled snapshot" if key in snapshots else "Unavailable", str(exc)
    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict((k, (d, s, e)) for k,d,s,e in pool.map(get, DATASETS))

def fmt(v, digits=0, prefix="", suffix=""):
    return "N/A" if pd.isna(v) else f"{prefix}{v:,.{digits}f}{suffix}"

def display(frame, columns=None):
    df = frame[columns] if columns else frame
    st.dataframe(df, hide_index=True, use_container_width=True,
                 column_config={c: st.column_config.NumberColumn(format="%.2f")
                                for c in df.select_dtypes(include="floating").columns})

def csv_download(df, name, key):
    st.download_button("Download CSV", df.to_csv(index=False).encode("utf-8"), file_name=name,
                       mime="text/csv", key=key)

def secondary(key):
    data, source, error = sources[key]
    if not data:
        st.warning(f"{DATASETS[key][2]} unavailable: {error}")
        return None
    st.caption(f"{source} · Retrieved {data['retrieved_at']}")
    if error: st.warning("API unavailable; displaying bundled snapshot.")
    return pd.DataFrame(data["rows"])

st.title("Ben Franklin Transit")
st.caption("National Transit Database · Agency performance · NTD ID 00018")
with st.sidebar:
    st.header("Analysis filters")
    if st.button("Refresh NTD data", use_container_width=True):
        load_data.clear()
        st.rerun()
    st.caption("Live API queries are cached for 24 hours. No cloud database is needed.")
with st.spinner("Loading BFT NTD datasets…"):
    sources = load_data()
data, source, error = sources["metrics"]
if not data:
    st.error(f"Annual Metrics unavailable: {error}")
    st.stop()
if error: st.warning("Annual Metrics API unavailable. Using the verified bundled snapshot.")
st.caption(f"Annual Metrics source: {source} · Retrieved {data['retrieved_at']}")
try:
    raw = prepare_metrics(data["rows"])
except ValueError as exc:
    st.error(str(exc)); st.stop()
with st.sidebar:
    years = sorted(raw.report_year.unique(), reverse=True)
    year = st.selectbox("Report year", years)
    mode_labels = raw[["mode","Service"]].drop_duplicates()
    services = st.multiselect("Mode / type of service", sorted(raw.Service.unique()), default=sorted(raw.Service.unique()))
    exclude = st.checkbox("Exclude flagged annual metric values", value=False,
                         help="Flags apply to individual fields. Missing components suppress aggregate totals.")
if not services:
    st.info("Select at least one service.")
    st.stop()
frame = prepare_metrics(data["rows"], exclude)
filtered = frame[frame.Service.isin(services)]
current = filtered[filtered.report_year.eq(year)]
if current.empty:
    st.info("No records for the selected report year and services.")
    st.stop()
annual = summarize(filtered, ["report_year"])
now = annual[annual.report_year.eq(year)].iloc[0]
prev_rows = annual[annual.report_year.eq(year-1)]
prev = prev_rows.iloc[0] if not prev_rows.empty else None
# YoY only when service coverage matches exactly.
comparable = prev is not None and set(current.Service) == set(filtered[filtered.report_year.eq(year-1)].Service)
if not comparable: prev = None

def metric_cards(specs):
    cols = st.columns(len(specs))
    for col, (label, digits, prefix, suffix) in zip(cols,specs):
        value = now[label]
        delta = None
        if prev is not None and pd.notna(value) and pd.notna(prev[label]) and prev[label] != 0:
            delta = f"{(value / prev[label] - 1)*100:+.1f}% vs {year-1}"
        col.metric(label, fmt(value,digits,prefix,suffix), delta, delta_color="off")

overview, modes, trends, profile, finance, reliability, quality = st.tabs(
    ["Overview","Service performance","Historical trends","Agency profile","Operating expenses","Reliability","Data & methodology"])

with overview:
    st.subheader(f"Report year {year}")
    st.caption("Selected NTD mode/service combinations; nominal dollars. Boardings are unlinked passenger trips.")
    metric_cards([("Boardings",0,"",""),("Revenue hours",0,"",""),("Revenue miles",0,"",""),("Operating expenses ($)",0,"$","")])
    metric_cards([("Boardings / revenue hour",2,"",""),("Cost / boarding ($)",2,"$",""),("Cost / revenue hour ($)",2,"$",""),("Farebox recovery (%)",2,"","%")])
    by_mode = summarize(current, ["Service"])
    left,right = st.columns(2)
    with left:
        st.subheader("Boardings by service")
        st.bar_chart(by_mode.set_index("Service")["Boardings"], color="#176C91")
    with right:
        st.subheader("Operating expenses by service")
        st.bar_chart(by_mode.set_index("Service")["Operating expenses ($)"], color="#176C91")
    st.subheader("Performance summary")
    display(by_mode, ["Service","Boardings","Revenue hours","Revenue miles","Boardings / revenue hour","Cost / boarding ($)","Cost / revenue hour ($)","Farebox recovery (%)"])
    csv_download(by_mode, f"bft_performance_{year}.csv","overview")

with modes:
    st.subheader("Service productivity and utilization")
    display(summarize(current,["Service"]))
    svc = secondary("service")
    if svc is not None:
        st.subheader("Actual versus scheduled revenue miles")
        svc = svc[svc["max_time_period"].eq("Annual Total")].copy()
        svc["report_year"] = pd.to_numeric(svc["report_year"],errors="coerce")
        svc = svc.merge(current[KEY+["Service"]],on=KEY,how="inner",validate="one_to_one")
        cols = {"sum_actual_vehicles_passenger_car_revenue_miles":"Actual revenue miles",
                "sum_scheduled_vehicles_passenger_car_revenue_miles":"Scheduled revenue miles",
                "sum_actual_vehicles_passenger_deadhead_miles":"Deadhead miles",
                "sum_actual_vehicles_passenger_car_miles":"Total vehicle miles"}
        for old,new in cols.items(): svc[new]=pd.to_numeric(svc.get(old),errors="coerce")
        svc["Actual / scheduled (%)"]=100*svc["Actual revenue miles"].div(svc["Scheduled revenue miles"].where(svc["Scheduled revenue miles"]>0))
        svc["Deadhead share (%)"]=100*svc["Deadhead miles"].div(svc["Total vehicle miles"].where(svc["Total vehicle miles"]>0))
        display(svc,["Service",*cols.values(),"Actual / scheduled (%)","Deadhead share (%)","questionable_record"])
        st.caption("Service-by-mode has a record-level questionable flag. Flagged records remain visible for review; this is not on-time performance or trip completion.")
        if svc["questionable_record"].map(questionable).any(): st.warning("Some selected service records are flagged questionable by NTD.")

with trends:
    st.subheader("Historical self-benchmarking")
    st.caption("2022–2025 where available. Annual figures are recalculated from selected service records, not averages of mode-level ratios.")
    chosen=st.selectbox("Trend indicator",list(RAW.values())+list(RATIOS),index=0)
    st.line_chart(annual.set_index("report_year")[[chosen]],color="#176C91")
    series=summarize(filtered,["report_year","Service"])
    st.subheader("Trend by service")
    st.line_chart(series.pivot(index="report_year",columns="Service",values=chosen))
    display(annual)
    csv_download(annual,"bft_annual_trends.csv","trends")

with profile:
    p=secondary("profile")
    if p is not None:
        st.subheader("Agency profile · 2025")
        st.caption("Agency-wide context, irrespective of the report-year or mode filters.")
        row=p.iloc[0]
        cols=st.columns(3)
        for col,label,field in zip(cols,["Service area population","Service area (sq mi)","Agency VOMS"],["service_area_pop","service_area_sq_miles","total_voms"]):
            col.metric(label,fmt(pd.to_numeric(row.get(field),errors="coerce")))
        fields={"agency_name":"Agency","reporter_type":"Reporter type","organization_type":"Organization type","city":"City","state":"State","uza_name":"Primary UZA","population":"Primary UZA population","reporting_module":"Reporting module","fy_end_date":"Fiscal year end"}
        display(pd.DataFrame([{"Field":label,"Value":str(row.get(key,"N/A"))} for key,label in fields.items()]))

with finance:
    exp=secondary("expenses")
    if exp is not None:
        st.subheader(f"Expenses by function · {year}")
        exp["report_year"]=pd.to_numeric(exp.report_year,errors="coerce")
        exp=exp.merge(current[KEY+["Service","Operating expenses ($)"]],on=KEY,how="inner",validate="one_to_one")
        funcs={"vehicle_operations":"Vehicle operations","vehicle_maintenance":"Vehicle maintenance","facility_maintenance":"Facility maintenance","general_administration":"General administration","total":"Reported total","separate_report_amount":"Separate report amount"}
        for a,b in funcs.items(): exp[b]=pd.to_numeric(exp.get(a),errors="coerce")
        exp["Difference vs Annual Metrics"]=exp["Reported total"]-exp["Operating expenses ($)"]
        display(exp,["Service",*funcs.values(),"Difference vs Annual Metrics"])
        st.bar_chart(exp.set_index("Service")[list(funcs.values())[:4]],stack=True)
        st.caption("Separate-report amounts are shown separately; no additional amount is added to Annual Metrics. Expenses are nominal and reflect NTD accounting, not BFT's internal hourly planning rate.")
        csv_download(exp[["Service",*funcs.values(),"Difference vs Annual Metrics"]],f"bft_expenses_{year}.csv","expenses")

with reliability:
    st.subheader("Mechanical reliability · 2025")
    st.caption("Vehicle Maintenance is a 2025 dataset; earlier years are not estimated.")
    if year != 2025:
        st.info("Select report year 2025 to view the available mechanical failure data.")
    else:
        m=secondary("maintenance")
        if m is not None:
            m=m.rename(columns={"tos":"type_of_service"})
            m=m.merge(current[["mode","type_of_service","Service","Revenue miles"]],on=["mode","type_of_service"],how="inner",validate="one_to_one")
            for c in ["major_failures","other_failures","total_failures"]: m[c]=pd.to_numeric(m[c],errors="coerce")
            m["Revenue miles / major failure"]=m["Revenue miles"].div(m["major_failures"].where(m["major_failures"]>0))
            m["Major failures / 100k revenue miles"]=100000*m["major_failures"].div(m["Revenue miles"].where(m["Revenue miles"]>0))
            display(m,["Service","major_failures","other_failures","total_failures","Revenue miles","Revenue miles / major failure","Major failures / 100k revenue miles"])
            st.caption("Zero failures yield an undefined miles-per-failure ratio, not infinity. Mechanical failures are distinct from safety events and OTP.")

with quality:
    st.subheader("Data quality and source inventory")
    display(quality_table(raw[raw.report_year.eq(year)&raw.Service.isin(services)]))
    st.caption("Blank/unset flag fields are treated as not flagged by the API; this is not proof of error-free data.")
    inventory=[]
    for k,(i,f,n) in DATASETS.items():
        d,s,e=sources[k]
        inventory.append({"Dataset":n,"ID":i,"Status":s,"Records":len(d["rows"]) if d else 0,"Retrieved (UTC)":d["retrieved_at"] if d else "","API error":e,"Portal":f"https://data.transportation.gov/d/{i}"})
    st.dataframe(pd.DataFrame(inventory),hide_index=True,use_container_width=True,
                 column_config={"Portal":st.column_config.LinkColumn("Source")})
    st.subheader("Performance indicator formulas")
    display(pd.DataFrame([{"Indicator":name,"Formula":f"{num} ÷ {den}"+(" × 100" if scale==100 else "")} for name,(num,den,scale) in RATIOS.items()]))
    st.markdown("**Aggregation:** totals sum mode/type-of-service rows; ratios divide summed numerators by summed denominators. Missing components suppress totals; zero denominators return N/A. Agency VOMS and populations are not summed across modes.")
    st.markdown("**Scope:** Demand response is an NTD modal category, not a separate CONNECT versus Dial-A-Ride breakdown. No route-level OTP, peer rankings, national percentiles, or composite scores are calculated in this phase.")
    with st.expander("Selected source records"):
        display(pd.DataFrame(current))
        csv_download(current,f"bft_annual_metrics_{year}.csv","raw")
