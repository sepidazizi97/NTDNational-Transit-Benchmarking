import pandas as pd
import numpy as np
import streamlit as st
from mb_data import *
st.set_page_config(page_title="National Transit Benchmarking | Motorbus",page_icon="🚌",layout="wide")
PAGES=["Industry Overview","Agency Profiles","Peer Selection","Performance Matrix","Composite Index","Historical Trends","Financial Analysis","Fleet and Assets","Workforce Analysis","Reliability and Safety","Motorbus Service Supply","Methodology and Data"]

@st.cache_data(ttl=86400,show_spinner=False)
def load(key,where=None):
    try:return get(key,where),"Live API",None
    except Exception as e:
        if where is None:
            try:return snapshot(key),"Bundled snapshot",str(e)
            except Exception:pass
        return None,"Unavailable",str(e)

def dataset(key,where=None):
    d,src,err=load(key,where)
    if d is None:st.warning(f"{SOURCES[key][1]} unavailable: {err}");return pd.DataFrame()
    st.caption(f"{SOURCES[key][1]} · {src} · {d['retrieved_at']}")
    if not d["rows"]:st.info("No reported records for this selection.")
    return pd.DataFrame(d["rows"])

def table(df):
    st.dataframe(df,hide_index=True,use_container_width=True,column_config={c:st.column_config.NumberColumn(format="%.2f") for c in df.select_dtypes(include="floating").columns})
def download(df,name):
    st.download_button("Download CSV",df.to_csv(index=False).encode(),name+".csv","text/csv",key=name)
def fmt(v,dec=0,prefix=""):return "N/A" if pd.isna(v) else f"{prefix}{v:,.{dec}f}"
def cards(items):
    cols=st.columns(len(items))
    for c,(label,value,dp,prefix) in zip(cols,items):c.metric(label,fmt(value,dp,prefix))

st.title("National Transit Benchmarking Dashboard")
st.caption("Motorbus (MB) · National Transit Database · Select any reporting agency")
with st.sidebar:
    st.header("Dashboard")
    page=st.radio("Module",PAGES,index=0)
    if st.button("Refresh API data"):load.clear();st.rerun()
    st.divider()
data,src,err=load("metrics")
if data is None:st.error(f"Annual Metrics unavailable: {err}");st.stop()
if err:st.warning("Live Annual Metrics unavailable; bundled data shown.")
with st.sidebar:
    exclude=st.checkbox("Exclude questionable values",True)
    raw=prepare(data["rows"],exclude)
    year=st.selectbox("Report year",sorted(raw.report_year.unique(),reverse=True))
    types=sorted(raw[raw.report_year.eq(year)].type_of_service.unique())
    tos=st.selectbox("Type of service",types,index=types.index("DO") if "DO" in types else 0,format_func=lambda x:{"DO":"Directly operated (DO)","PT":"Purchased transportation (PT)"}.get(x,x))
    pop=raw[(raw.report_year==year)&(raw.type_of_service==tos)].copy()
    service_data,service_src,service_error=load("service")
    if service_data:
        try:pop=attach_service(pop,service_data["rows"],exclude)
        except ValueError as e:service_error=str(e)
    for c in ["Revenue mileage ratio (%)","Actual / scheduled (%)","Service flag","Total vehicle miles","Deadhead miles","Scheduled revenue miles","Service actual revenue miles","Directional route miles"]:
        if c not in pop:pop[c]=np.nan
    agencies=pop.sort_values("agency"); names=dict(zip(agencies.ntd_id,agencies.agency))
    ids=list(names)
    aid=st.selectbox("Reference agency",ids,index=ids.index("00018") if "00018" in ids else 0,format_func=lambda x:f"{names[x]} ({x})")
    n=st.slider("Peer count",5,30,15)
    with st.expander("Peer selection settings"):
        weights=[st.slider(label,0,100,w,key=f"w{i}") for i,(label,w) in enumerate(zip(["UZA population","Mode VOMS","Revenue hours"],[50,25,25]))]
        public=st.checkbox("Comparable public organization types",True)
        bound=st.selectbox("Size ratio limit",["None","2×","1.5×"])
ref=pop.loc[pop.ntd_id.eq(aid)].iloc[0]
try:_,peers,candidates,eligible=peer_selection(pop,aid,n,weights,public,{"None":None,"2×":2,"1.5×":1.5}[bound]);peer_err=None
except Exception as e:peers=pop.iloc[:0].copy();candidates=eligible=0;peer_err=str(e)
same=pop[pop.reporter_type.eq(ref.reporter_type)]
if ref["Ambiguous grain"]:st.warning("Multiple source records at this agency/year/service grain; core quantitative values are suppressed pending reconciliation.")
st.caption(f"{year} · MB / {tos} · {ref.agency} · Annual Metrics: {src}")
def require_peers():
    if peer_err or peers.empty:st.warning(peer_err or "No comparable peers found.");st.stop()
def basic(r):
    cards([(k,r[k],d,p) for k,d,p in [("Boardings",0,""),("Revenue hours",0,""),("Revenue miles",0,""),("Operating expenses",0,"$")]])
    cards([(k,r[k],2,p) for k,p in [("Boardings / revenue hour",""),("Cost / boarding","$"),("Cost / revenue hour","$"),("Farebox recovery (%)","")]])

if page=="Industry Overview":
    st.header("Industry Overview")
    st.caption("All reporting types in the selected year and service type. Totals are sums of available values; coverage is disclosed.")
    totals=pop[list(RAW.values())].sum(min_count=1)
    cards([("Agencies",len(pop),0,""),("Boardings",totals["Boardings"],0,""),("Revenue hours",totals["Revenue hours"],0,""),("Operating expenses",totals["Operating expenses"],0,"$")])
    st.subheader("National annual trends")
    national=raw[raw.type_of_service.eq(tos)].groupby("report_year")[["Boardings","Revenue hours","Revenue miles"]].sum(min_count=1)
    st.line_chart(national[["Boardings"]])
    st.subheader("National data coverage")
    table(pd.DataFrame({"Measure":list(RAW.values()),"Valid records":[pop[c].notna().sum() for c in RAW.values()],"Total records":len(pop)}))
    metric=st.selectbox("National distribution",list(RATIOS),index=0)
    vals=pop[metric].dropna(); hist=pd.cut(vals, bins=12).value_counts(sort=False);st.bar_chart(pd.DataFrame({"Agencies":hist.values},index=hist.index.astype(str)))
    st.caption(f"Agency median: {fmt(vals.median(),2)} · Valid agencies: {len(vals)}")
    top=pop[["agency","state",metric]].dropna().sort_values(metric,ascending=RATIOS[metric][3]=="lower")
    table(top);download(top,"national_mb_distribution")

elif page=="Agency Profiles":
    st.header(ref.agency)
    st.caption(f"{ref.city}, {ref.state} · {ref.reporter_type} · {ref.organization_type}")
    basic(ref)
    cards([("Primary UZA population",ref.primary_uza_population,0,""),("Peak bus vehicles",ref["Peak vehicles"],0,"")])
    table(pd.DataFrame([{"UZA":ref.get("uza_name"),"NTD ID":aid,"Mode":"MB","Type of service":tos,"Report year":year}]))
    if year==2025:
        d=dataset("profile",f"ntd_id='{aid}'")
        if not d.empty:table(d[[c for c in ["agency_name","service_area_pop","service_area_sq_miles","population","region","reporter_type","url"] if c in d]])
        st.caption("Service-area and primary UZA context are agency-wide, not MB-only population.")

elif page=="Peer Selection":
    st.header("Peer Selection");require_peers()
    cards([("Eligible records",eligible,0,""),("Candidate peers",candidates,0,""),("Selected peers",len(peers),0,"")])
    st.caption("Same reporter type, year, mode and service type. Log-standardized population, VOMS and revenue hours; weighted Euclidean distance; smaller is closer. Optional public-organization filter applies to public/local reference agencies.")
    show=peers[["ntd_id","agency","state",*FEATURES,"Distance"]].copy();show.insert(0,"Rank",range(1,len(show)+1))
    table(show);download(show,"mb_peer_list")
    st.bar_chart(show.set_index("agency")["Distance"],horizontal=True)

elif page=="Performance Matrix":
    st.header("Performance Matrix");require_peers()
    m=matrix(ref,peers)
    def color(row):
        v=row["Gap (%)"];d=row["Direction"]
        c="" if pd.isna(v) or d=="context" else "background-color: #DDF3E4" if (v>0)==(d=="higher") else "background-color: #FBE3E3"
        return [c if x=="Gap (%)" else "" for x in row.index]
    st.dataframe(m.style.apply(color,axis=1).format(precision=2,na_rep="N/A"),hide_index=True,use_container_width=True)
    st.caption("Green indicates favorable gap for directional metrics; red unfavorable. Context indicators are neutral. Peers exclude the reference agency; missing values are excluded per indicator.")
    metric=st.selectbox("Compare agencies",list(RATIOS))
    chart=pd.concat([pd.DataFrame({"agency":[ref.agency],metric:[ref[metric]]}),peers[["agency",metric]]]).dropna()
    st.bar_chart(chart.set_index("agency")[metric],horizontal=True);download(m,"mb_performance_matrix")
    st.subheader("Individual agency performance")
    individual=pd.concat([pop[pop.ntd_id.eq(aid)],peers],ignore_index=True)[["agency","state",*RATIOS,"Revenue mileage ratio (%)"]]
    table(individual);download(individual,"mb_individual_peer_metrics")

elif page=="Composite Index":
    st.header("Composite Index")
    st.info("Exploratory TCPI—not a validated measure of overall agency success. Three equal-weight dimensions by default; five core metrics. Uses complete cases only, never substitutes missing values.")
    scope=st.radio("Reference population",["National (same reporter type)","Selected peers + reference"],horizontal=True)
    if scope.startswith("Selected"):require_peers();pool=pd.concat([pop[pop.ntd_id.eq(aid)],peers])
    else:pool=same
    cols=st.columns(3);w=[c.slider(k,0,100,33,key="tc"+k) for c,k in zip(cols,CORE)]
    if sum(w)==0:st.warning("Set a positive weight.");st.stop()
    scored=score(pool,w);st.caption(f"Complete cases: {len(scored)} of {len(pool)} · percentile ranks (0–100), with lower cost per hour favored; other core indicators higher favored. High fleet utilization may not always be desirable.")
    one=scored[scored.ntd_id.eq(aid)]
    if one.empty or pd.isna(one.iloc[0].TCPI):st.warning("Selected agency is not scoreable under this configuration (missing or flagged core indicators, or insufficient complete cases).")
    else:cards([("TCPI",one.iloc[0].TCPI,1,"")]+[(c,one.iloc[0][c],1,"") for c in CORE])
    table(pd.DataFrame([{"Dimension":k,"Indicators":"; ".join(v),"Weight (%)":100*wi/sum(w)} for (k,v),wi in zip(CORE.items(),w)]))
    if len(scored)>=3:
        t=scored[["ntd_id","agency",*CORE,"TCPI"]].sort_values("TCPI",ascending=False)
        table(t);download(t,"mb_composite_index")

elif page=="Historical Trends":
    st.header("Historical Trends")
    metric=st.selectbox("Annual indicator",list(RAW.values())+list(RATIOS))
    hist=raw[(raw.ntd_id==aid)&(raw.type_of_service==tos)].sort_values("report_year")
    st.line_chart(hist.set_index("report_year")[metric]);table(hist[["report_year",*RAW.values(),*RATIOS]])
    st.subheader("Monthly ridership and service")
    monthly=dataset("monthly",f"ntd_id='{aid}' AND mode='MB' AND tos='{tos}' AND date >= '2022-01-01T00:00:00.000'")
    if not monthly.empty:
        monthly=num(monthly,["upt","vrh","vrm"]);monthly["date"]=pd.to_datetime(monthly.date)
        if monthly.date.duplicated().any():st.warning("Multiple monthly records per date; showing source rows without aggregation.");table(monthly)
        else:st.line_chart(monthly.set_index("date")[["upt"]]);table(monthly[["date","upt","vrh","vrm"]].sort_values("date"))

elif page=="Financial Analysis":
    st.header("Financial Analysis");basic(ref)
    st.caption("Nominal dollars; fare revenue and operating expenses are MB / selected service type only.")
    df=dataset("expenses")
    if not df.empty:
        df=normalize_ids(df);df=df[(df.ntd_id==aid)&(df.report_year==year)&(df.type_of_service==tos)]
        fields=["vehicle_operations","vehicle_maintenance","facility_maintenance","general_administration","reduced_reporter_expenses","total","separate_report_amount"]
        if not df.empty:table(num(df,fields)[fields]);st.bar_chart(df.set_index("agency")[fields[:4]],stack=True)
    if not peers.empty:fm=matrix(ref,peers);table(fm[fm.Metric.str.contains("Cost|Farebox")])

elif page=="Fleet and Assets":
    st.header("Fleet and Assets")
    cards([("Peak MB vehicles",ref["Peak vehicles"],0,""),("Revenue hours / peak vehicle",ref["Revenue hours / peak vehicle"],2,"")])
    if year==2025:
        fleet=dataset("fleet",f"ntd_id='{aid}' AND modes='MB/{tos}'")
        if not fleet.empty:
            fleet=num(fleet,["active_fleet_vehicles","manufacture_year","useful_life_benchmark"])
            fleet["Age"]=year-fleet.manufacture_year
            valid=fleet.dropna(subset=["active_fleet_vehicles","Age"]);total=valid.active_fleet_vehicles.sum()
            cards([("Dedicated single-mode active vehicles",fleet.active_fleet_vehicles.sum(min_count=1),0,""),("Weighted age (years)",(valid.Age*valid.active_fleet_vehicles).sum()/total if total>0 else np.nan,1,"")])
            table(fleet[[c for c in ["vehicle_type","manufacturer","model","fuel_type","active_fleet_vehicles","manufacture_year","Age","useful_life_benchmark"] if c in fleet]])
        st.caption("Inventory is 2025 only; exact MB/service-type records, shared fleets excluded. Inventory vehicles differ from VOMS.")
    if not peers.empty:table(pd.concat([pop[pop.ntd_id.eq(aid)],peers])[["agency","Peak vehicles","Revenue hours / peak vehicle","Revenue mileage ratio (%)"]])
    cap=dataset("capital",f"ntd_id='{aid}' AND modecd='MB' AND typeofservicecd='{tos}' AND report_year='{year}'")
    if not cap.empty:table(cap[[c for c in cap if c.startswith("sum_")]])

elif page=="Workforce Analysis":
    st.header("Workforce Analysis")
    d=dataset("workforce")
    if not d.empty:
        d=normalize_ids(d);d=d[(d.ntd_id==aid)&(d.report_year==year)&(d.type_of_service==tos)]
        fs=["vehicle_operations_hours","vehicle_maintenance_hours","facility_maintenance_hours","general_administration_hours","capital_labor_hours","total_hours","total_employee_count"]
        if d.empty:st.info("No matching workforce observations; purchased transportation reporting is limited.")
        else:
            d=num(d,fs);table(d[["full_or_part_time",*fs]])
            hours=d.total_hours.sum(min_count=len(d));cards([("Reported labor hours",hours,0,""),("Revenue hours / labor hour",ref["Revenue hours"]/hours if hours>0 else np.nan,2,"")])
    st.caption("Employee counts and labor hours are reporting measures; DO/PT coverage differs. No missing data is imputed.")
    if not peers.empty:
        wdata=dataset("workforce")
        if not wdata.empty:
            wdata=normalize_ids(wdata);wdata=wdata[(wdata.report_year==year)&(wdata.type_of_service==tos)]
            wdata=num(wdata,["total_hours"])
            labor=wdata.groupby("ntd_id").total_hours.agg(lambda x:x.sum(min_count=len(x))).rename("Reported labor hours")
            comp=pd.concat([pop[pop.ntd_id.eq(aid)],peers]).merge(labor,on="ntd_id",how="left")
            comp["Revenue hours / labor hour"]=comp["Revenue hours"].div(comp["Reported labor hours"].where(comp["Reported labor hours"]>0))
            st.subheader("Labor productivity by agency")
            table(comp[["agency","Reported labor hours","Revenue hours / labor hour"]])

elif page=="Reliability and Safety":
    st.header("Reliability and Safety")
    if year==2025:
        d=dataset("maintenance")
        if not d.empty:
            d=d[(d.ntd_id==aid)&(d.tos==tos)]
            if not d.empty:
                d=num(d,["major_failures","total_failures"]);m=d.major_failures.sum(min_count=len(d))
                cards([("Major mechanical failures",m,0,""),("Major failures / 100k VRM",100000*m/ref["Revenue miles"] if ref["Revenue miles"]>0 else np.nan,2,""),("Revenue miles / major failure",ref["Revenue miles"]/m if m>0 else np.nan,0,"")])
        if not peers.empty:
            md=dataset("maintenance")
            if not md.empty:
                md=md[md.tos.eq(tos)].copy();md=num(md,["major_failures"])
                md=md[~md.ntd_id.duplicated(keep=False)]
                comp=pd.concat([pop[pop.ntd_id.eq(aid)],peers]).merge(md[["ntd_id","major_failures"]],on="ntd_id",how="left")
                comp["Major failures / 100k VRM"]=100000*comp.major_failures.div(comp["Revenue miles"].where(comp["Revenue miles"]>0))
                st.subheader("Mechanical reliability comparison")
                table(comp[["agency","major_failures","Revenue miles","Major failures / 100k VRM"]])
    else:st.info("Mechanical failure snapshot is 2025 only.")
    s=dataset("safety",f"_5_digit_ntd_id='{aid}' AND mode='MB' AND type_of_service='{tos}' AND year='{year}'")
    if not s.empty:
        cols=["year","month","vehicle_revenue_miles","total_events","total_collisions","total_injuries"]
        s=num(s,cols[2:]);table(s[cols]);st.caption("Monthly safety exposure and events; verify complete month coverage before computing annual rates. Not OTP.")

elif page=="Motorbus Service Supply":
    st.header("Motorbus Service Supply")
    if service_error:st.warning(f"Service API: {service_error}")
    cards([("Actual revenue miles",ref["Service actual revenue miles"],0,""),("Scheduled revenue miles",ref["Scheduled revenue miles"],0,""),("Actual / scheduled (%)",ref["Actual / scheduled (%)"],1,"")])
    table(pd.DataFrame([{"Revenue mileage ratio (%)":ref["Revenue mileage ratio (%)"],"Deadhead miles":ref["Deadhead miles"],"Directional route miles":ref["Directional route miles"],"Service flag":ref["Service flag"]}]))
    st.caption("Actual/scheduled mileage is a service-supply measure, not on-time performance. Record-level questionable flags suppress the revenue-mileage score by default.")
    if not peers.empty:table(pd.concat([pop[pop.ntd_id.eq(aid)],peers])[["agency","Revenue hours","Revenue miles","Peak vehicles","Actual / scheduled (%)","Service flag"]])

else:
    st.header("Methodology and Data")
    table(pd.DataFrame([{"Dataset":v[1],"ID":v[0],"Portal":f"https://data.transportation.gov/d/{v[0]}"} for v in SOURCES.values()]))
    table(pd.DataFrame([{"Indicator":k,"Formula":f"{v[0]} / {v[1]}"+(" × 100" if v[2]==100 else ""),"Direction":v[3]} for k,v in RATIOS.items()]))
    st.markdown("**Scope:** Only MB; directly operated and purchased transportation are separate. Every agency available in Annual Metrics can be selected. No agency-wide financial or fleet totals are assigned to motorbus. National sums disclose available-record coverage. Ambiguous duplicate agency/year/TOS groups remain selectable; core values are suppressed rather than double counted. Questionable flags and missing values can affect comparisons.")
    st.markdown("**Peer screening:** weighted Euclidean distance after log-transform and standardization; same reporter type, year, mode and TOS. UZA population is a proxy, not actual service-area population. **TCPI:** complete-case percentile ranking; the reference group determines the scores. Preliminary, not a validated ranking.")
    st.markdown("**Data architecture:** Live public APIs with daily in-memory caching; bundled compressed snapshots of core national MB records as fallback. Supplemental selected-agency queries require API access. No paid database.")
