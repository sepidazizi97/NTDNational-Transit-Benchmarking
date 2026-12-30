"""National motorbus benchmarking — agency profiles, peer and financial analysis."""
import html
import pandas as pd
import numpy as np
import altair as alt
import streamlit as st
from mb_data import *
from advanced import *
st.set_page_config(page_title="Transit Benchmarking | Motorbus",page_icon="🚌",layout="wide")
PAGES=["Agency Profiles","Peer Selection","Performance Matrix","Composite Index","Historical Trends","Financial Analysis","Fleet and Assets","Workforce Analysis","Reliability and Safety","Motorbus Service Supply","Network and Service Design"]
st.markdown("""<style>
.block-container{max-width:1420px;padding-top:2rem;padding-bottom:3rem}
[data-testid="stSidebar"]{background:#12263e;color:#fff;border-right:1px solid #28435f}
[data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3,[data-testid="stSidebar"] label,[data-testid="stSidebar"] p{color:#e3edf8}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#c8d9e8}
[data-testid="stSidebar"] [data-testid="stRadio"] label{padding:.32rem .2rem}
[data-testid="stMetric"]{background:#fff;padding:17px 18px;border:1px solid #dce6ef;border-radius:12px;min-height:112px;box-shadow:0 2px 6px #12263e09}
[data-testid="stMetricLabel"]{color:#576f85;font-size:.82rem}
[data-testid="stMetricValue"]{font-size:1.9rem;font-weight:700;color:#102c46}
h1,h2,h3{color:#102c46;letter-spacing:-.035em}
.hero{background:linear-gradient(115deg,#102c46,#174e65);border-radius:16px;padding:28px 32px;margin-bottom:18px;color:#fff;box-shadow:0 6px 18px #16354b18}
.hero .eyebrow{font-size:.72rem;letter-spacing:.15em;color:#8fe2d6;font-weight:700;text-transform:uppercase}
.hero h1{font-size:2.05rem;margin:.35rem 0;color:#fff;line-height:1.18}
.hero .sub{color:#d4e8ec;font-size:.92rem}
.note{background:#eaf5f4;border-left:4px solid #1a9d8a;padding:12px 16px;border-radius:5px;color:#234e5e}
[data-testid="stDataFrame"]{border:1px solid #dce6ef;border-radius:8px;overflow:hidden}
</style>""",unsafe_allow_html=True)
@st.cache_data(ttl=86400,show_spinner=False)
def load(key,where=None,live=False):
    # Snapshot-first for large national datasets; optional live query and fallback.
    if not live and where is None:
        try:return snapshot(key),"Bundled snapshot",None
        except Exception:pass
    try:return get(key,where),"Live API",None
    except Exception as e:
        if where is None:
            try:return snapshot(key),"Bundled snapshot",str(e)
            except Exception:pass
        return None,"Unavailable",str(e)
def dataset(key,where=None):
    d,src,err=load(key,where,live)
    if d is None:st.warning(f"{SOURCES[key][1]} unavailable: {err}");return pd.DataFrame()
    st.caption(f"{SOURCES[key][1]} · {src} · {d['retrieved_at'][:10]}")
    if err:st.warning("Live query unavailable; showing saved snapshot.")
    if not d["rows"]:st.info("No records reported for the selected scope.")
    return pd.DataFrame(d["rows"])
def table(df):
    st.dataframe(df,hide_index=True,use_container_width=True,column_config={c:st.column_config.NumberColumn(format="%.2f") for c in df.select_dtypes(include="floating").columns})
def download(df,name):
    st.download_button("Download CSV",df.to_csv(index=False).encode(),name+".csv","text/csv",key=name)
def fmt(v,dec=0,prefix=""):
    if pd.isna(v):return "N/A"
    return f"{prefix}{v:,.{dec}f}"
def cards(items):
    for i in range(0,len(items),4):
        cols=st.columns(min(4,len(items)-i))
        for c,(label,value,dp,prefix) in zip(cols,items[i:i+4]):c.metric(label,fmt(value,dp,prefix))
def chart_bar(d,label,value,refname=None,unit="",sort=True):
    d=d[[label,value]].dropna().copy()
    if d.empty:st.info("No valid observations for chart.");return
    color=alt.condition(alt.datum[label]==refname,alt.value("#0f9b8e"),alt.value("#849eb1")) if refname else alt.value("#267c95")
    ch=alt.Chart(d).mark_bar(cornerRadiusEnd=4).encode(y=alt.Y(label+":N",sort="-x" if sort else None,title=None,axis=alt.Axis(labelLimit=270)),x=alt.X(value+":Q",title=unit or value),color=color,tooltip=[label,alt.Tooltip(value+":Q",format=",.2f")]).properties(height=max(180,min(650,len(d)*30)))
    st.altair_chart(ch,use_container_width=True)
def chart_line(d,x,y):
    d=d[[x,y]].dropna()
    if d.empty:return
    ch=alt.Chart(d).mark_line(point=alt.OverlayMarkDef(filled=True,size=65),color="#087e86",strokeWidth=3).encode(x=alt.X(x+":O" if x=="report_year" else x+":T",title=None),y=alt.Y(y+":Q",title=y,scale=alt.Scale(zero=False)),tooltip=[x,alt.Tooltip(y+":Q",format=",.2f")]).properties(height=280)
    st.altair_chart(ch,use_container_width=True)
def getset(keys):
    out={}
    for k in keys:
        d,src,err=load(k,None,live)
        if d:out[k]=d["rows"]
        else:st.warning(f"{SOURCES[k][1]} unavailable")
    return out
with st.sidebar:
    st.markdown("### TRANSIT / BENCHMARK")
    st.caption("National motorbus · Agency intelligence")
    page=st.radio("Analysis",PAGES,label_visibility="collapsed")
    st.divider()
    live=st.toggle("Live API mode",value=False,help="Default uses compact versioned API snapshots for speed; enable to retrieve the latest published records. Supplemental queries run live.")
    if st.button("Refresh API cache",use_container_width=True):load.clear();st.rerun()
    exclude=st.checkbox("Exclude questionable values",True)
d,src,err=load("metrics",None,live)
if not d:st.error(f"Annual Metrics unavailable: {err}");st.stop()
raw=prepare(d["rows"],exclude)
service_data,service_src,service_error=load("service",None,live)
if service_data:
    try:raw=attach_service(raw,service_data["rows"],exclude)
    except ValueError as e:service_error=str(e)
for c in ["Revenue mileage ratio (%)","Actual / scheduled (%)","Service flag","Total vehicle miles","Deadhead miles","Scheduled revenue miles","Service actual revenue miles","Directional route miles","Reported service-area population","Reported service-area square miles","Service-area density","Primary UZA square miles","Primary UZA density"]:
    if c not in raw:raw[c]=np.nan
with st.sidebar:
    year=st.selectbox("Report year",sorted(raw.report_year.unique(),reverse=True))
    types=sorted(raw[raw.report_year.eq(year)].type_of_service.unique())
    tos=st.selectbox("Type of service",types,index=types.index("DO") if "DO" in types else 0,format_func=lambda x:{"DO":"Directly operated (DO)","PT":"Purchased (PT)"}.get(x,x))
    pop=raw[(raw.report_year==year)&(raw.type_of_service==tos)].copy()
    names=dict(zip(pop.sort_values("agency").ntd_id,pop.sort_values("agency").agency));ids=list(names)
    aid=st.selectbox("Reference agency",ids,index=ids.index("00018") if "00018" in ids else 0,format_func=lambda x:f"{names[x]} ({x})")
    n=st.slider("Peer count",5,30,15)
    model=st.selectbox("Peer model",list(MODELS))
    with st.expander("Similarity controls"):
        regional=st.checkbox("Same historical region",False)
        public=st.checkbox("Comparable public organization types",True)
        bound=st.selectbox("Maximum ratio for active variables",["None","2×","1.5×"])
        fs,default=MODELS[model]
        weights=[st.slider(k.replace("primary_uza_population","Primary UZA population"),0,100,v,key="feature"+model+str(i)) for i,(k,v) in enumerate(zip(fs,default))]
ref=pop.loc[pop.ntd_id.eq(aid)].iloc[0]
try:_,peers,candidates,eligible,features=advanced_peers(pop,aid,n,model,weights,regional,public,{"None":None,"2×":2,"1.5×":1.5}[bound]);peer_err=None
except Exception as e:peers=pop.iloc[:0].copy();candidates=eligible=0;features=MODELS[model][0];peer_err=str(e)
same=pop[pop.reporter_type.eq(ref.reporter_type)]
cohort=pd.concat([pop[pop.ntd_id.eq(aid)],peers],ignore_index=True)
st.markdown(f'<div class="hero"><div class="eyebrow">{html.escape(page)} / {year} / MB–{html.escape(tos)}</div><h1>{html.escape(str(ref.agency))}</h1><div class="sub">{html.escape(str(ref.city))}, {html.escape(str(ref.state))} &nbsp; • &nbsp; NTD {aid} &nbsp; • &nbsp; {html.escape(str(ref.reporter_type))} &nbsp; • &nbsp; {len(peers)} selected peers</div></div>',unsafe_allow_html=True)
st.caption(f"Annual Metrics · {src} · retrieved {d['retrieved_at'][:10]} | Service: {service_src}")
if err:st.warning("Live Annual Metrics unavailable; showing snapshot.")
if ref["Ambiguous grain"]:st.warning("Multiple source records at this agency/year/service grain; core values suppressed pending reconciliation.")
def require_peers():
    if peer_err or peers.empty:st.warning(peer_err or "No comparable peers found.");st.stop()
def basic(r):
    cards([(k,r[k],dp,p) for k,dp,p in [("Boardings",0,""),("Revenue hours",0,""),("Revenue miles",0,""),("Operating expenses",0,"$"),("Boardings / revenue hour",2,""),("Cost / boarding",2,"$"),("Cost / revenue hour",2,"$"),("Farebox recovery (%)",2,"")]])
def expanded(base=None):
    return wide_benchmark(cohort if base is None else base,getset(["expenses","types","capital","capitaluse","workforce"]),exclude)
def show_comparison(x,metrics,name):
    m=compare(x,aid,metrics)
    def colors(row):
        v=row["Gap (%)"];d=row["Direction"]
        c="" if pd.isna(v) or d=="context" or v==0 else "background-color:#d8f0e8;color:#0b654f" if (v>0)==(d=="higher") else "background-color:#fbe8e4;color:#a14239"
        return [c if k=="Gap (%)" else "" for k in row.index]
    st.dataframe(m.style.apply(colors,axis=1).format(precision=2,na_rep="N/A"),hide_index=True,use_container_width=True)
    download(m,name)
    st.caption("Peer medians exclude reference; valid-peer counts shown per KPI. Only defensible directional metrics are color coded.")
    return m

if page=="Agency Profiles":
    basic(ref)
    st.subheader("Geography and market context")
    a,b=st.columns(2)
    with a:
        st.markdown("#### Primary urbanized area (UZA)")
        st.caption(str(ref.get("uza_name","Not reported")))
        cards([("UZA population",ref.primary_uza_population,0,""),("UZA square miles",ref["Primary UZA square miles"],1,""),("UZA density / sq mi",ref["Primary UZA density"],0,"")])
        st.caption("Census-defined urban area associated with the reporter; not the agency's legal taxing boundary.")
    with b:
        st.markdown("#### NTD-reported service area")
        cards([("Service-area population",ref["Reported service-area population"],0,""),("Service-area square miles",ref["Reported service-area square miles"],1,""),("Service-area density / sq mi",ref["Service-area density"],0,"")])
        st.caption("Agency-reported service geography. NTD does not establish that it matches a Public Transportation Benefit Area (PTBA) legal boundary; verify separately before using that label.")
    st.info("Geographic indicators describe the agency's market and service environment, not MB-exclusive residents. The UZA and reported service area overlap but use different definitions.")
    st.subheader("Reporting methods · 2025 NTD")
    if year!=2025:st.caption("The current methods dataset is report year 2025; not assumed to describe earlier years.")
    methods=dataset("methods")
    if not methods.empty:
        m=methods[methods.ntd_id.eq(aid)]
        if m.empty:st.info("No 2025 methods record found.")
        else:
            fs={"did_the_agency_use_apcs_in":"APCs used by agency","mode_tos_using_apcs_for_upt":"APC modes/TOS for boardings","mode_tos_using_apcs_for_pmt":"APC modes/TOS for passenger miles","unlinked_passenger_trip_data":"UPT collection method","passenger_mile_data":"PMT collection method","funding_type":"Reporting funding type"}
            for _,r in m.iterrows():
                for field,label in fs.items():
                    v=r.get(field)
                    if isinstance(v,(bool,np.bool_)):v="Yes" if v else "No"
                    if v is None or (not isinstance(v,str) and pd.isna(v)):v="Not reported"
                    with st.container(border=True):
                        st.markdown("**"+label+"**");st.write(str(v))
            st.caption("Verbatim reported agency methods may cover several modes. A 'No' APC response does not prove that manual counting was used; MB-specific method text is shown in the reported descriptions.")
    st.subheader("Record and quality")
    table(pd.DataFrame([{"NTD ID":aid,"Reporting organization":ref.organization_type,"Mode":"MB","Type of service":tos,"Year":year,"Service record flag":ref["Service flag"]}]))
    flagrows=[{"Field":k,"Flag":str(ref.get(v,"Not marked"))} for k,v in FLAGS.items()]
    table(pd.DataFrame(flagrows))

elif page=="Peer Selection":
    require_peers()
    cards([("Eligible incl. reference",eligible,0,""),("Candidate peers",candidates,0,""),("Selected",len(peers),0,""),("Closest distance",peers.Distance.iloc[0],3,"")])
    st.subheader("Similarity-ranked agencies")
    show=peers[["ntd_id","agency","state",*features,"Distance"]].copy();show.insert(0,"Rank",range(1,len(show)+1));table(show);download(show,"advanced_mb_peer_list")
    chart_bar(show,"agency","Distance",unit="Weighted standardized distance (lower = closer)",sort=False)
    st.subheader("Market context and fleet size")
    dx="Service-area density" if "Service-area density" in features else "Primary UZA density"
    scatter=cohort[["agency",dx,"Peak vehicles"]].dropna().copy()
    scatter["Reference"]=np.where(scatter.agency.eq(ref.agency),"Reference","Peer")
    if not scatter.empty:
        ch=alt.Chart(scatter).mark_circle(size=105,opacity=.85).encode(x=alt.X(dx+":Q",title="People per square mile"),y=alt.Y("Peak vehicles:Q",title="MB vehicles operated in maximum service"),color=alt.Color("Reference:N",scale=alt.Scale(domain=["Reference","Peer"],range=["#087e86","#879fb1"])),tooltip=["agency",dx,"Peak vehicles"]).properties(height=300)
        st.altair_chart(ch,use_container_width=True)
    st.subheader("What drives the match?")
    row=peers.iloc[0]; contributions=[{"Variable":k,"Squared distance contribution":row.get("Contribution: "+k,np.nan)} for k in features]
    chart_bar(pd.DataFrame(contributions),"Variable","Squared distance contribution")
    with st.expander("Research basis and interpretation",expanded=True):
        st.write("Perk and Kamp (2004), Benchmark Rankings for Transit Systems in the United States, pp. 10–12, grouped systems geographically, then considered service-area population, service-area density, total MB operating expenses, VOMS and annual total vehicle miles. This dashboard uses their variables in an optional article-inspired model, but modernizes the algorithm with weighted log-standardized Euclidean distance and nearest neighbors. It is not a replication of their discrete scoring categories.")
        st.write("The default structural model uses reported service-area population and density (market context) plus peak vehicles and revenue hours (operating scale). Financial expenses are optional because selecting peers on costs can reduce observed cost differences. Same year, MB, TOS and reporter type are mandatory. No missing inputs are imputed. Annual total vehicle miles may carry a broad service-record flag; it is displayed and should be reviewed before treating the article-inspired group as final.")
        st.write("Relative weights are normalized to 100%. Optional geographic constraint uses the five historical regional groups. UZA fallback is an explicitly distinct model rather than a silent replacement of unavailable service-area data.")
    st.subheader("Sensitivity to financial variables")
    try:
        altmodel="Article-inspired (includes expenses)" if model!="Article-inspired (includes expenses)" else "Structural (service area)"
        _,ap,_,_,_=advanced_peers(pop,aid,n,altmodel,None,regional,public,{"None":None,"2×":2,"1.5×":1.5}[bound])
        overlap=len(set(peers.ntd_id)&set(ap.ntd_id));st.metric("Common peers",f"{overlap} / {len(peers)}")
        table(pd.DataFrame({"Alternative peer":ap.agency,"State":ap.state,"Distance":ap.Distance,"Also in selected model":ap.ntd_id.isin(peers.ntd_id)}))
        st.caption(f"Alternative: {altmodel}, its default weights. Distances are not comparable between models.")
    except ValueError as e:st.info(str(e))

elif page=="Performance Matrix":
    require_peers();f=expanded()
    group=st.radio("KPI family",list(GROUPS),horizontal=True)
    show_comparison(f,GROUPS[group],"expanded_"+group.lower().replace(" ","_"))
    metric=st.selectbox("Compare individual agencies",GROUPS[group])
    chart_bar(f,"agency",metric,str(ref.agency))
    st.subheader("Individual agency matrix")
    matrix=f[["agency","state",*GROUPS[group]]].copy()
    def tint(col):
        if col.name not in PREFERRED:return [""]*len(col)
        rank=col.rank(pct=True,ascending=PREFERRED[col.name]=="higher")
        return ["" if pd.isna(v) else "background-color:#d8f0e8;color:#0b654f" if v>=.75 else "background-color:#fbe8e4;color:#a14239" if v<=.25 else "" for v in rank]
    st.dataframe(matrix.style.apply(tint,axis=0).format(precision=2,na_rep="N/A"),hide_index=True,use_container_width=True)
    st.caption("Green/red = top/bottom quartile among displayed agencies for directional KPIs only; neutral measures are uncolored.")
    download(matrix,"individual_"+group.lower().replace(" ","_"))

elif page=="Composite Index":
    st.info("Exploratory TCPI · same five core measures as previous release. No financial sustainability index yet; agency-wide and MB-specific metrics must not be conflated.")
    scope=st.radio("Reference population",["National (same reporter type)","Selected peers + reference"],horizontal=True)
    if scope.startswith("Selected"):require_peers();pool=cohort
    else:pool=same
    cs=st.columns(3);w=[c.slider(k,0,100,33,key="tc"+k) for c,k in zip(cs,CORE)]
    if sum(w)==0:st.warning("Set a positive weight.");st.stop()
    scored=score(pool,w);st.caption(f"Complete cases {len(scored)} / {len(pool)} · percentile scores, complete cases only.")
    a=scored[scored.ntd_id.eq(aid)]
    if a.empty or pd.isna(a.iloc[0].TCPI):st.warning("Reference is not scoreable because core metrics are unavailable/flagged or the comparison population is too small.")
    else:cards([("TCPI",a.iloc[0].TCPI,1,"")]+[(c,a.iloc[0][c],1,"") for c in CORE])
    if len(scored)>=3:
        t=scored[["ntd_id","agency",*CORE,"TCPI"]].sort_values("TCPI",ascending=False);table(t);download(t,"mb_TCPI")

elif page=="Historical Trends":
    st.subheader("Annual performance")
    hist=raw[(raw.ntd_id==aid)&(raw.type_of_service==tos)].sort_values("report_year")
    hist=wide_benchmark(hist,getset(["expenses","types","capital","capitaluse","workforce"]),exclude)
    options=list(dict.fromkeys(sum(GROUPS.values(),[])))
    met=st.selectbox("Annual KPI",options,index=0);chart_line(hist,"report_year",met)
    h=hist[["report_year",met]].copy();h["Annual change (%)"]=h[met].pct_change(fill_method=None)*100;table(h);download(h,"historical_kpi")
    st.subheader("Monthly ridership and service")
    m=dataset("monthly",f"ntd_id='{aid}' AND mode='MB' AND tos='{tos}' AND date >= '2022-01-01T00:00:00.000'")
    if not m.empty:
        m=num(m,["upt","vrh","vrm"]);m["date"]=pd.to_datetime(m.date)
        if m.date.duplicated().any():st.warning("Multiple source records per month; displaying unaggregated rows.");table(m)
        else:
            mon=st.selectbox("Monthly measure",["upt","vrh","vrm"],format_func=lambda x:{"upt":"Boardings","vrh":"Revenue hours","vrm":"Revenue miles"}[x])
            chart_line(m.sort_values("date"),"date",mon);table(m[["date","upt","vrh","vrm"]].sort_values("date"))

elif page=="Financial Analysis":
    f=expanded();r=f[f.ntd_id.eq(aid)].iloc[0]
    tabs=st.tabs(["Operating cost","Expense structure","Fare revenue","Funding sources · agency","Financial position · agency","Capital investment"])
    with tabs[0]:
        cards([(k,r[k],2 if "/" in k else 0,"$") for k in ["Operating expenses","Cost / revenue hour","Cost / boarding","Cost / revenue mile","Net operating cost","Net cost / boarding","Net cost / revenue hour","Fare / boarding"]])
        show_comparison(f,GROUPS["Operating finance"],"finance_operating")
        st.caption("Net cost is OE less fare revenue, not the actual subsidy received. Dollars nominal.")
    with tabs[1]:
        st.subheader("What drives operating expenditure?")
        for title,fields in [("By function",list(FUNCTIONS.values())[:5]),("By expense type",[x for x in TYPES.values() if x!="Type reported total"])]:
            st.markdown("#### "+title);chart_bar(pd.DataFrame({"Expense":fields,"Amount":[r.get(x) for x in fields]}),"Expense","Amount",unit="Nominal dollars")
        show_comparison(f,GROUPS["Expense structure"],"finance_expenses")
        st.caption("Functions and expense types are two representations of the same base: do not add the classifications together. Missing components are not assumed zero; separately reported purchased service requires reconciliation.")
    with tabs[2]:
        cards([("Fare revenue",r["Fare revenue"],0,"$"),("Fare / boarding",r["Fare / boarding"],2,"$"),("Farebox recovery (%)",r["Farebox recovery (%)"],2,"")])
        if year==2025:
            fa=dataset("fares")
            if not fa.empty:
                fa=fa[(fa.ntd_id==aid)&(fa.tos==tos)&(fa.expense_type.eq("Funds Earned During Period"))];fa=num(fa,["passenger_paid_fares","organization_paid_fares","total_fares"])
                table(fa[["passenger_paid_fares","organization_paid_fares","total_fares"]])
        else:st.info("Detailed fare breakdown is 2025 only; historical fare totals use Annual Metrics.")
        st.caption("Farebox recovery is descriptive, not an automatic performance ranking.")
    with tabs[3]:
        st.info("Agency-wide funds cover all modes, not MB alone. 2025 Revenue Sources.")
        rv=dataset("revenue")
        if not rv.empty:
            dd=funding(rv);cat=st.selectbox("Funding reporting category",["Funds Expended on Operations","Funds Expended on Capital","Funds Earned During Period"])
            dd=dd[dd.funds_expended_type.eq(cat)];piv=dd.pivot(index="ntd_id",columns="funding_category",values="total")
            if aid in piv.index:
                row=piv.loc[aid];chart_bar(row.rename("Amount").reset_index(),"funding_category","Amount",unit="Nominal dollars")
                table(dd[dd.ntd_id.eq(aid)][["funding_category","funds_expended_type","total"]])
                shares=piv.div(piv.sum(axis=1,min_count=piv.shape[1]).where(lambda s:s>0),axis=0)*100
                z=cohort[["ntd_id","agency"]].merge(shares.reset_index(),on="ntd_id",how="left");st.subheader("Funding source shares (%) · comparable agencies");table(z)
            else:st.info("No compatible agency funding record.")
            st.caption("Exclude non-added revenues. Earned, operating-expended and capital-expended categories must never be summed. Shares require all displayed funding categories to be observed.")
    with tabs[4]:
        st.info("Agency-wide balance sheet · 2025 only. Do not assign these assets or obligations to motorbus operations.")
        fd=dataset("finances")
        if not fd.empty:
            b=cohort[["ntd_id","agency"]].merge(finance_agency(fd),on="ntd_id",how="left")
            rr=b[b.ntd_id.eq(aid)].iloc[0]
            cards([(k,rr[k],2 if k in ["Current ratio","Liabilities / assets (%)"] else 0,"" if k in ["Current ratio","Liabilities / assets (%)"] else "$") for k in ["Total assets","Total liabilities","Cash","Net position","Working capital","Current ratio","Liabilities / assets (%)"]])
            show_comparison(b,[k for k in b.columns if k not in ["ntd_id","agency"]],"agency_balance_sheet")
            st.caption("Cash may be restricted or committed. Current ratio and liabilities-to-assets are contextual financial position measures, not normative rankings.")
    with tabs[5]:
        cards([("Capital expenditures",r["Capital expenditures"],0,"$"),("Existing service capital",r["Existing service capital"],0,"$"),("Expansion capital",r["Expansion capital"],0,"$"),("Capital / peak vehicle",r["Capital / peak vehicle"],0,"$")])
        chart_bar(pd.DataFrame({"Asset":list(CAP.values())[1:],"Capital dollars":[r[k] for k in list(CAP.values())[1:]]}),"Asset","Capital dollars")
        show_comparison(f,GROUPS["Capital investment"],"capital_finance")
        st.caption("Capital by mode and capital by use describe the same investment base; do not add them. Annual capital spending is lumpy; consult historical trends.")

elif page=="Fleet and Assets":
    cards([("Peak MB vehicles",ref["Peak vehicles"],0,""),("Revenue hours / peak vehicle",ref["Revenue hours / peak vehicle"],2,"")])
    if year==2025:
        id_list=",".join("'"+x+"'" for x in cohort.ntd_id.unique())
        inv=dataset("fleet",f"ntd_id in ({id_list}) AND modes='MB/{tos}'")
        if not inv.empty:
            inv=num(inv,["active_fleet_vehicles","manufacture_year","useful_life_benchmark","seating_capacity","standing_capacity","average_lifetime_miles_per"]);inv["Age"]=year-inv.manufacture_year;inv["Over ULB"]=np.where(inv.Age.notna()&inv.useful_life_benchmark.notna(),(inv.Age>=inv.useful_life_benchmark).astype(float),np.nan)
            def summarize(g):
                w=g.active_fleet_vehicles
                def weighted(c):
                    ok=w.notna()&g[c].notna()&(w>0);return (w[ok]*g.loc[ok,c]).sum()/w[ok].sum() if ok.any() else np.nan
                return pd.Series({"Active dedicated MB vehicles":w.sum(min_count=len(w)),"Weighted fleet age":weighted("Age"),"At or beyond ULB (%)":100*weighted("Over ULB"),"Weighted lifetime miles":weighted("average_lifetime_miles_per"),"Age-covered vehicles":w[g.Age.notna()].sum(min_count=1),"ULB-covered vehicles":w[g["Over ULB"].notna()].sum(min_count=1)})
            fleet=inv.groupby("ntd_id").apply(summarize,include_groups=False).reset_index()
            fc=cohort[["ntd_id","agency"]].merge(fleet,on="ntd_id",how="left")
            rr=fc[fc.ntd_id.eq(aid)].iloc[0];cards([(k,rr[k],1,"") for k in ["Active dedicated MB vehicles","Weighted fleet age","At or beyond ULB (%)","Weighted lifetime miles"]])
            show_comparison(fc,[k for k in fc.columns if k not in ["ntd_id","agency"]],"fleet_assets")
            a=inv[inv.ntd_id.eq(aid)];fuel=a.groupby("fuel_type").active_fleet_vehicles.sum(min_count=1).reset_index();chart_bar(fuel,"fuel_type","active_fleet_vehicles")
            table(a[[c for c in ["vehicle_type","manufacturer","model","fuel_type","active_fleet_vehicles","Age","useful_life_benchmark"] if c in a]])
        st.caption("2025 inventory. Exact MB/TOS records only; shared fleets excluded. ULB percentages and ages use valid vehicle counts, which are disclosed. Inventory active fleet is not VAMS or VOMS.")
    else:st.info("Detailed inventory available for 2025 only.")
    f=expanded();show_comparison(f,GROUPS["Fleet & supply"]+["Capital expenditures","Vehicle capital share (%)"],"fleet_utilization")

elif page=="Workforce Analysis":
    f=expanded();r=f[f.ntd_id.eq(aid)].iloc[0]
    cards([(k,r[k],2 if "/" in k else 0,"$" if "cost" in k.lower() else "") for k in ["Labor hours","Reported employee count","Revenue hours / employee hour","Boardings / employee hour","Labor cost / employee hour","Labor cost / revenue hour"]])
    cols=["Operations labor hours","Maintenance labor hours","Facility labor hours","Administration labor hours","Capital labor hours"];chart_bar(pd.DataFrame({"Function":cols,"Hours":[r[x] for x in cols]}),"Function","Hours")
    show_comparison(f,GROUPS["Workforce"],"workforce_productivity")
    st.caption("Counts and labor hours are reported measures, not necessarily headcount or FTE equivalence. Purchased transportation coverage is limited.")

elif page=="Reliability and Safety":
    if year==2025:
        m=dataset("maintenance")
        if not m.empty:
            m=m[m.tos.eq(tos)];m=m[~m.ntd_id.duplicated(keep=False)];m=num(m,["major_failures","other_failures","total_failures"])
            z=cohort.merge(m[["ntd_id","major_failures","other_failures","total_failures"]],on="ntd_id",how="left")
            z["Major failures / 100k VRM"]=safe_div(z.major_failures,z["Revenue miles"])*100000
            z["Revenue miles / major failure"]=safe_div(z["Revenue miles"],z.major_failures)
            show_comparison(z,["major_failures","other_failures","total_failures","Major failures / 100k VRM","Revenue miles / major failure"],"mechanical_reliability")
    else:st.info("Mechanical failure data is 2025 only.")
    s=dataset("safety",f"_5_digit_ntd_id='{aid}' AND mode='MB' AND type_of_service='{tos}' AND year='{year}'")
    if not s.empty:table(s[["year","month","vehicle_revenue_miles","total_events","total_collisions","total_injuries"]])
    st.caption("Reported events depend on thresholds and exposure. Not an on-time performance measure.")

elif page=="Motorbus Service Supply":
    cards([("Actual revenue miles",ref["Service actual revenue miles"],0,""),("Scheduled revenue miles",ref["Scheduled revenue miles"],0,""),("Actual / scheduled (%)",ref["Actual / scheduled (%)"],1,""),("Deadhead miles",ref["Deadhead miles"],0,"")])
    show_comparison(cohort,GROUPS["Fleet & supply"],"motorbus_supply")
    st.caption("Actual/scheduled mileage is not on-time performance. Service record flags are broad and not proof every field is invalid; the revenue-mileage composite input is suppressed for flagged records.")


elif page=="Network and Service Design":
    from gtfs_page import render
    render(aid,tos,year,cohort,live)
