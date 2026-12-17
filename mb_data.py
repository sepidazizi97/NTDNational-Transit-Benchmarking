"""Public NTD API and motorbus-only analytical functions."""
import json, gzip, math
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen,Request
import numpy as np
import pandas as pd

BASE="https://data.transportation.gov/resource/"
ROOT=Path(__file__).parent/"data"
SOURCES={
 "metrics":("ekg5-frzt","Annual Metrics","mode='MB'"),
 "service":("4fir-qbim","Service by Mode","mode='MB' AND max_time_period='Annual Total'"),
 "expenses":("dkxx-zjd6","Operating expenses by function","mode='MB'"),
 "workforce":("uyv8-9jek","Employees by mode and employee type","mode='MB'"),
 "maintenance":("isnd-pat7","Vehicle Maintenance (2025)","mode='MB'"),
 "fleet":("ifzt-j53d","Revenue Vehicle Inventory (2025)",None),
 "monthly":("8bui-9xvu","Complete Monthly Ridership",None),
 "safety":("5ti2-5uiv","Monthly Modal Time Series",None),
 "profile":("jm7a-9hsy","Reporter Agency Information (2025)",None),
 "capital":("2667-vitc","Capital Expenses by Mode","modecd='MB'"),
 "capitaluse":("fphd-jyyj","Capital Expenses by Capital Use","modecd='MB'"),
 "types":("j5uj-anzx","Operating expenses by type","mode='MB'"),
 "revenue":("vg59-wfc4","Revenue Sources (2025)",None),
 "finances":("6yg6-66im","Statement of Finances (2025)",None),
 "fares":("t8dd-ic28","Fare Revenue (2025)","mode='MB'"),
 "methods":("2uv9-2gqm","Data Collection Methods (2025)",None),
}
KEY=["ntd_id","report_year","type_of_service"]
RAW={"unlinked_passenger_trips":"Boardings","vehicle_revenue_hours":"Revenue hours","vehicle_revenue_miles":"Revenue miles","passenger_miles":"Passenger miles","total_operating_expenses":"Operating expenses","fare_revenues_earned":"Fare revenue","mode_voms":"Peak vehicles"}
FLAGS={"unlinked_passenger_trips":"unlinked_passenger_trips_1","vehicle_revenue_hours":"vehicle_revenue_hours_1","vehicle_revenue_miles":"vehicle_revenue_miles_1","passenger_miles":"passenger_miles_questionable","total_operating_expenses":"total_operating_expenses_1","fare_revenues_earned":"fare_revenues_earned_1"}
RATIOS={
 "Boardings / revenue hour":("Boardings","Revenue hours",1,"higher","passengers_per_hour_1"),
 "Boardings / revenue mile":("Boardings","Revenue miles",1,"higher",None),
 "Passenger miles / revenue mile":("Passenger miles","Revenue miles",1,"higher",None),
 "Cost / revenue hour":("Operating expenses","Revenue hours",1,"lower","cost_per_hour_questionable"),
 "Cost / boarding":("Operating expenses","Boardings",1,"lower","cost_per_passenger_1"),
 "Cost / passenger mile":("Operating expenses","Passenger miles",1,"lower","cost_per_passenger_mile_1"),
 "Farebox recovery (%)":("Fare revenue","Operating expenses",100,"context","fare_revenues_per_total_1"),
 "Revenue hours / peak vehicle":("Revenue hours","Peak vehicles",1,"higher",None),
 "Average trip length":("Passenger miles","Boardings",1,"context",None),
 "Revenue speed":("Revenue miles","Revenue hours",1,"context",None),
}
FEATURES=["primary_uza_population","Peak vehicles","Revenue hours"]
WEIGHTS=[.5,.25,.25]
CORE={"Service effectiveness":["Boardings / revenue hour","Passenger miles / revenue mile"],"Cost efficiency":["Cost / revenue hour"],"Fleet utilization":["Revenue hours / peak vehicle","Revenue mileage ratio (%)"]}
def flag(v):return str(v).strip().lower() not in {"","none","nan","<na>","false","0","n","no"}
def get(key,where=None):
    id,_,default=SOURCES[key]; where=where or default
    rows=[]
    while True:
        q={"$limit":1000,"$offset":len(rows),"$order":"_5_digit_ntd_id,report_year,type_of_service" if key=="service" else "ntd_id,report_year,typeofservicecd" if key=="capital" else ":id"}
        if where:q["$where"]=where
        if key=="service":
            q["$select"]="_5_digit_ntd_id,report_year,mode,type_of_service,questionable_record,sum_actual_vehicles_passenger_car_miles,sum_actual_vehicles_passenger_deadhead_miles,sum_scheduled_vehicles_passenger_car_revenue_miles,sum_actual_vehicles_passenger_car_revenue_miles,sum_directional_route_miles,max_primary_uza_area_sq_miles,max_service_area_population,max_service_area_sq_miles"
        with urlopen(Request(BASE+id+".json?"+urlencode(q),headers={"User-Agent":"National-MB-Benchmarking/1.0"}),timeout=35) as r:batch=json.load(r)
        if not isinstance(batch,list):raise ValueError("Unexpected API response")
        rows.extend(batch)
        if len(batch)<1000:break
        if len(rows)>100000:raise ValueError("Query too large; narrow the filter")
    return {"retrieved_at":datetime.now(timezone.utc).isoformat(),"rows":rows}
def snapshot(key):
    p=ROOT/(key+".json.gz")
    with gzip.open(p,"rt",encoding="utf-8") as f:return json.load(f)
def snapshot_write(key,d):
    ROOT.mkdir(exist_ok=True)
    p=ROOT/(key+".json.gz")
    with gzip.open(p,"wt",encoding="utf-8") as f:json.dump(d,f)
def num(df,cols):
    for c in cols:df[c]=pd.to_numeric(df[c],errors="coerce") if c in df else np.nan
    return df
def normalize_ids(df,field="ntd_id"):
    df=df.rename(columns={field:"ntd_id"}) if field!="ntd_id" else df.copy()
    df["ntd_id"]=df.ntd_id.astype(str).str.zfill(5)
    if "report_year" in df:df["report_year"]=pd.to_numeric(df.report_year,errors="raise").astype(int)
    return df
def prepare(rows,exclude=True):
    df=normalize_ids(pd.DataFrame(rows))
    if not df["mode"].eq("MB").all():raise ValueError("Non-MB annual metrics")
    df["Ambiguous grain"]=df.duplicated(KEY,keep=False)
    # Rural multi-state reporting can repeat identifiers; retain selectable agency metadata,
    # but never arbitrarily sum or choose numerical records until allocations are reconciled.
    df=df.drop_duplicates(KEY).copy()
    df.loc[df["Ambiguous grain"],list(RAW)+["primary_uza_population"]]=np.nan
    df=num(df,list(RAW)+["primary_uza_population"])
    for raw,label in RAW.items():
        df[label]=df[raw]
        f=FLAGS.get(raw)
        if exclude and f in df:df.loc[df[f].map(flag),label]=np.nan
    for label,(n,d,s,_,f) in RATIOS.items():
        df[label]=df[n].div(df[d].where(df[d]>0))*s
        if exclude and f in df:df.loc[df[f].map(flag),label]=np.nan
    return df
def attach_service(df,rows,exclude=True):
    s=normalize_ids(pd.DataFrame(rows),"_5_digit_ntd_id")
    if not s["mode"].eq("MB").all():raise ValueError("Invalid service grain")
    s=s.loc[~s.duplicated(KEY,keep=False)].copy()
    fields={"sum_actual_vehicles_passenger_car_miles":"Total vehicle miles","sum_actual_vehicles_passenger_deadhead_miles":"Deadhead miles","sum_scheduled_vehicles_passenger_car_revenue_miles":"Scheduled revenue miles","sum_actual_vehicles_passenger_car_revenue_miles":"Service actual revenue miles","sum_directional_route_miles":"Directional route miles","max_primary_uza_area_sq_miles":"Primary UZA square miles","max_service_area_population":"Reported service-area population","max_service_area_sq_miles":"Reported service-area square miles"}
    s=num(s,list(fields)).rename(columns=fields)
    s["Service flag"]=s.get("questionable_record","")
    result=df.merge(s[KEY+list(fields.values())+["Service flag"]],on=KEY,how="left",validate="one_to_one")
    result["Revenue mileage ratio (%)"]=100*result["Revenue miles"].div(result["Total vehicle miles"].where(result["Total vehicle miles"]>0))
    # broad service-record quality flag: conservative exclusion from scoring
    if exclude:result.loc[result["Service flag"].map(flag),"Revenue mileage ratio (%)"]=np.nan
    result["Actual / scheduled (%)"]=100*result["Service actual revenue miles"].div(result["Scheduled revenue miles"].where(result["Scheduled revenue miles"]>0))
    result["Primary UZA density"]=result.primary_uza_population.div(result["Primary UZA square miles"].where(result["Primary UZA square miles"]>0))
    result["Service-area density"]=result["Reported service-area population"].div(result["Reported service-area square miles"].where(result["Reported service-area square miles"]>0))
    result["Peer total vehicle miles"]=result["Total vehicle miles"]
    return result
def peer_selection(pop,target_id,n=15,weights=WEIGHTS,public_only=True,ratio=None):
    f=pop.copy()
    target_rows=f[f.ntd_id.eq(target_id)]
    if target_rows.empty:raise ValueError("Unknown reference agency")
    f=f[f.reporter_type.eq(target_rows.iloc[0].reporter_type)].copy()
    valid=f[FEATURES].gt(0).all(axis=1)&np.isfinite(f[FEATURES]).all(axis=1)
    f=f.loc[valid].copy()
    if target_id not in f.ntd_id.values:raise ValueError("Selected agency lacks valid peer variables")
    w=np.array(weights,float)
    if w.sum()<=0 or (w<0).any():raise ValueError("Set at least one positive weight")
    w=w/w.sum()
    x=np.log(f[FEATURES]); sd=x.std(ddof=0)
    if (sd==0).any():raise ValueError("A peer variable has no variation")
    z=(x-x.mean())/sd; idx=f.index[f.ntd_id.eq(target_id)][0]
    f["Distance"]=np.sqrt(((z-z.loc[idx])**2*w).sum(axis=1))
    ref=f.loc[idx]; c=f[(f.ntd_id!=target_id)&(f.reporter_type==ref.reporter_type)].copy()
    if public_only and ref.organization_type in ["Independent Public Agency or Authority of Transit Service","City, County or Local Government Unit or Department of Transportation"]:
        c=c[c.organization_type.isin(["Independent Public Agency or Authority of Transit Service","City, County or Local Government Unit or Department of Transportation"])]
    if ratio:
        r=c[FEATURES].div(ref[FEATURES].astype(float))
        c=c[r.ge(1/ratio).all(axis=1)&r.le(ratio).all(axis=1)]
    c=c.sort_values(["Distance","ntd_id"]); return ref,c.head(n),len(c),len(f)
def matrix(ref,peers):
    rows=[]
    for col in list(RATIOS)+["Revenue mileage ratio (%)"]:
        if col not in peers:continue
        p=peers[col].dropna(); v=ref[col]; med=p.median()
        direction=RATIOS[col][3] if col in RATIOS else "context"
        gap=(v/med-1)*100 if pd.notna(v) and pd.notna(med) and med!=0 else np.nan
        rows.append({"Metric":col,"Agency":v,"Peer median":med,"Peer Q1":p.quantile(.25),"Peer Q3":p.quantile(.75),"Gap (%)":gap,"Valid peers":len(p),"Direction":direction})
    return pd.DataFrame(rows)
def score(pop,weights=(1,1,1)):
    w=np.asarray(weights,float)
    if (w<0).any() or w.sum()<=0:raise ValueError("Positive category weight required")
    needed=sum(CORE.values(),[]); f=pop.dropna(subset=needed).copy()
    if len(f)<3:return f.assign(TCPI=np.nan)
    for cat,cols in CORE.items():
        scores=[]
        for col in cols:
            low=col=="Cost / revenue hour"
            scores.append((f[col].rank(method="average",ascending=not low)-1)/(len(f)-1)*100)
        f[cat]=sum(scores)/len(scores)
    f["TCPI"]=sum(f[c]*wi for c,wi in zip(CORE,w))/w.sum()
    return f
