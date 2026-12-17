"""Context-aware peer selection and finance/asset KPI calculations."""
import numpy as np
import pandas as pd
from mb_data import KEY, normalize_ids, num, flag

REGIONS={
"Northwest":"AK ID MT OR WA WY".split(),
"Southwest":"AZ CA CO HI NV NM OK TX UT".split(),
"Midwest":"IL IN IA KS KY MI MN MO NE ND OH SD WI".split(),
"Northeast":"CT DE DC ME MD MA NH NJ NY PA RI VT".split(),
"Southeast":"AL AR FL GA LA MS NC SC TN VA WV".split()}
REGION={state:r for r,states in REGIONS.items() for state in states}
MODELS={
"Structural (service area)":(["Reported service-area population","Service-area density","Peak vehicles","Revenue hours"],[25,25,25,25]),
"Article-inspired (includes expenses)":(["Reported service-area population","Service-area density","Operating expenses","Peak vehicles","Total vehicle miles"],[20]*5),
"Structural (primary UZA fallback)":(["primary_uza_population","Primary UZA density","Peak vehicles","Revenue hours"],[25]*4),
}
PUBLIC=["Independent Public Agency or Authority of Transit Service","City, County or Local Government Unit or Department of Transportation"]
def advanced_peers(pop,aid,n=15,model="Structural (service area)",weights=None,regional=False,public=True,ratio=None):
    features,default=MODELS[model]; weights=np.array(default if weights is None else weights,float)
    if len(weights)!=len(features) or (weights<0).any() or not np.isfinite(weights).all() or weights.sum()<=0:raise ValueError("At least one positive finite weight required")
    w=weights/weights.sum(); cols=[f for f,x in zip(features,w) if x>0];w=w[w>0]
    f=pop.copy().reset_index(drop=True)
    target=f[f.ntd_id.eq(aid)]
    if target.empty:raise ValueError("No reference agency")
    ref=target.iloc[0]; f=f[f.reporter_type.eq(ref.reporter_type)].copy()
    if regional:
        r=REGION.get(ref.state)
        if not r:raise ValueError("Reference location outside the five historical US regions; choose nationwide.")
        f=f[f.state.map(REGION).eq(r)]
    if public and ref.organization_type in PUBLIC:f=f[f.organization_type.isin(PUBLIC)]
    for col in cols:
        if col not in f:f[col]=np.nan
    f[cols]=f[cols].apply(pd.to_numeric,errors="coerce")
    f=f.loc[f[cols].gt(0).all(axis=1)&np.isfinite(f[cols]).all(axis=1)].copy()
    idx=f.index[f.ntd_id.eq(aid)]
    if len(idx)!=1:raise ValueError("Reference is missing positive values for the weighted variables. Adjust weights or choose UZA fallback; no imputation is used.")
    x=np.log(f[cols]);sd=x.std(ddof=0)
    if len(f)<2 or sd.isna().any() or (sd<=1e-12).any():raise ValueError("Insufficient variable variation in eligible reference population.")
    z=(x-x.mean())/sd; delta=z-z.loc[idx[0]]
    for col,wi in zip(cols,w):f["Contribution: "+col]=delta[col]**2*wi
    f["Distance"]=np.sqrt((delta**2*w).sum(axis=1))
    ref=f.loc[idx[0]];c=f[f.ntd_id.ne(aid)].copy()
    if ratio:
        # explicit size guard on all active variables
        r=c[cols].div(ref[cols].astype(float));c=c[r.ge(1/ratio).all(axis=1)&r.le(ratio).all(axis=1)]
    c=c.sort_values(["Distance","ntd_id"]); p=c.head(n).copy()
    return ref,p,len(c),len(f),cols

FUNCTIONS={"vehicle_operations":"Vehicle operations","vehicle_maintenance":"Vehicle maintenance","facility_maintenance":"Facility maintenance","general_administration":"General administration","reduced_reporter_expenses":"Reduced reporter expenses","separate_report_amount":"PT reported separately","total":"Function reported total"}
TYPES={"operators_wages":"Operator wages","other_salaries_wages":"Other wages","operator_paid_absences":"Operator paid absences","other_paid_absences":"Other paid absences","fringe_benefits":"Fringe benefits","services":"Purchased services","fuel_and_lube":"Fuel and lubricants","tires":"Tires","other_materials_supplies":"Materials and supplies","utilities":"Utilities","casualty_and_liability":"Casualty and liability","taxes":"Taxes","purchased_transportation":"Purchased transportation in report","miscellaneous":"Miscellaneous","reduced_reporter_expenses":"Type reduced reporter expenses","total":"Type reported total"}
TYPE_FLAGS={"operators_wages":"operators_wages_questionable","other_salaries_wages":"other_salaries_wages_1","operator_paid_absences":"operator_paid_absences_1","other_paid_absences":"other_paid_absences_1","fringe_benefits":"fringe_benefits_questionable","services":"services_questionable","fuel_and_lube":"fuel_and_lube_questionable","tires":"tires_questionable","other_materials_supplies":"other_materials_supplies_1","utilities":"utilities_questionable","casualty_and_liability":"casualty_and_liability_1","taxes":"taxes_questionable","purchased_transportation":"purchased_transportation_1","miscellaneous":"miscellaneous_questionable","reduced_reporter_expenses":"reduced_reporter_expenses_1","total":"total_questionable"}
CAP={"sum_total":"Capital expenditures","sum_passenger_vehicles":"Passenger vehicle capital","sum_stations":"Station capital","sum_maintenance_buildings":"Maintenance building capital","sum_administrative_buildings":"Administrative building capital","sum_communication_information":"Technology capital","sum_fare_collection_equipment":"Fare equipment capital","sum_guideway":"Guideway capital","sum_other_vehicles":"Other vehicle capital","sum_other":"Other capital"}
WORK={"total_hours":"Labor hours","total_employee_count":"Reported employee count","vehicle_operations_hours":"Operations labor hours","vehicle_maintenance_hours":"Maintenance labor hours","facility_maintenance_hours":"Facility labor hours","general_administration_hours":"Administration labor hours","capital_labor_hours":"Capital labor hours"}
LABOR=["Operator wages","Other wages","Operator paid absences","Other paid absences","Fringe benefits"]
def safe_div(a,b):return a.div(b.where(b>0))
def attach_unique(base,rows,fields,exclude=True,flags=None,rename=None):
    if rows is None or len(rows)==0:
        return base.assign(**{x:np.nan for x in fields.values()})
    d=normalize_ids(pd.DataFrame(rows).rename(columns=rename or {}))
    d=d[~d.duplicated(KEY,keep=False)].copy();d=num(d,list(fields))
    if exclude:
        for col,f in (flags or {}).items():
            if f in d:d.loc[d[f].map(flag),col]=np.nan
    return base.merge(d[KEY+list(fields)].rename(columns=fields),on=KEY,how="left",validate="one_to_one")
def wide_benchmark(base,sets,exclude=True):
    f=base.copy()
    for k,fields,rename,flags in [("expenses",FUNCTIONS,None,{}),("types",TYPES,None,TYPE_FLAGS),("capital",CAP,{"typeofservicecd":"type_of_service"},{c:"count_"+c.removeprefix("sum_")+"_q" for c in CAP if c!="sum_total"})]:
        f=attach_unique(f,sets.get(k),fields,exclude,flags,rename)
    f["Total labor expenses"]=f[LABOR].sum(axis=1,min_count=len(LABOR))
    # Some type categories are omitted when not applicable; never fill blank with zero.
    rows=sets.get("capitaluse")
    if rows:
        d=normalize_ids(pd.DataFrame(rows).rename(columns={"typeofservicecd":"type_of_service"}));d=num(d,["total"])
        if exclude and "total_questionable" in d:d.loc[d.total_questionable.map(flag),"total"]=np.nan
        d["use"]=np.where(d.form_type.str.contains("Expansion",case=False,na=False),"Expansion capital",np.where(d.form_type.str.contains("Existing Service",case=False,na=False),"Existing service capital","Other"))
        d=d[~d.duplicated(KEY+["use"],keep=False)]; d=d.pivot(index=KEY,columns="use",values="total").reset_index()
        f=f.merge(d.drop(columns=["Other"],errors="ignore"),on=KEY,how="left",validate="one_to_one")
    for c in ["Expansion capital","Existing service capital"]:
        if c not in f:f[c]=np.nan
    rows=sets.get("workforce")
    if rows:
        d=normalize_ids(pd.DataFrame(rows)); bad=d.loc[d.duplicated(KEY+["full_or_part_time"],keep=False),KEY].drop_duplicates(); d=d.merge(bad.assign(_ambiguous=True),on=KEY,how="left"); d=d[d._ambiguous.isna()].copy();d=num(d,list(WORK))
        d=d.groupby(KEY)[list(WORK)].agg(lambda x:x.sum(min_count=len(x))).reset_index().rename(columns=WORK)
        f=f.merge(d,on=KEY,how="left",validate="one_to_one")
    for x in WORK.values():
        if x not in f:f[x]=np.nan
    f["Net operating cost"]=f["Operating expenses"]-f["Fare revenue"]
    for label,n,d,scale in [
        ("Cost / revenue mile","Operating expenses","Revenue miles",1),("Cost / total vehicle mile","Operating expenses","Total vehicle miles",1),("Net cost / boarding","Net operating cost","Boardings",1),("Net cost / revenue hour","Net operating cost","Revenue hours",1),("Fare / boarding","Fare revenue","Boardings",1),
        ("Capital / peak vehicle","Capital expenditures","Peak vehicles",1),("Capital / boarding","Capital expenditures","Boardings",1),("Capital / operating expenses (%)","Capital expenditures","Operating expenses",100),("Expansion capital share (%)","Expansion capital","Capital expenditures",100),("Existing service capital share (%)","Existing service capital","Capital expenditures",100),("Vehicle capital share (%)","Passenger vehicle capital","Capital expenditures",100),
        ("Vehicle maintenance / total mile","Vehicle maintenance","Total vehicle miles",1),("Fuel / total mile","Fuel and lubricants","Total vehicle miles",1),("Labor cost / revenue hour","Total labor expenses","Revenue hours",1),("Labor cost / employee hour","Total labor expenses","Labor hours",1),("Boardings / employee hour","Boardings","Labor hours",1),("Revenue hours / employee hour","Revenue hours","Labor hours",1),("Revenue miles / employee hour","Revenue miles","Labor hours",1),("Admin labor share (%)","Administration labor hours","Labor hours",100),("Maintenance labor hours / peak vehicle","Maintenance labor hours","Peak vehicles",1)]:
        f[label]=safe_div(f[n],f[d])*scale
    for label in list(FUNCTIONS.values())[:4]+["Total labor expenses","Fuel and lubricants","Fringe benefits","Purchased services","Materials and supplies","Casualty and liability"]:
        f[label+" share (%)"]=safe_div(f[label],f["Operating expenses"])*100
    return f
GROUPS={
"Service & productivity":["Boardings","Revenue hours","Revenue miles","Passenger miles","Boardings / revenue hour","Boardings / revenue mile","Passenger miles / revenue mile","Average trip length","Revenue speed"],
"Operating finance":["Operating expenses","Cost / revenue hour","Cost / boarding","Cost / passenger mile","Cost / revenue mile","Cost / total vehicle mile","Net operating cost","Net cost / boarding","Net cost / revenue hour","Fare revenue","Fare / boarding","Farebox recovery (%)"],
"Expense structure":list(FUNCTIONS.values())[:4]+[x+" share (%)" for x in list(FUNCTIONS.values())[:4]]+LABOR+["Total labor expenses","Total labor expenses share (%)","Fuel and lubricants","Fuel and lubricants share (%)","Purchased services","Vehicle maintenance / total mile","Fuel / total mile","Labor cost / revenue hour"],
"Capital investment":list(CAP.values())+["Expansion capital","Existing service capital","Capital / peak vehicle","Capital / boarding","Capital / operating expenses (%)","Expansion capital share (%)","Existing service capital share (%)","Vehicle capital share (%)"],
"Workforce":list(WORK.values())+["Labor cost / employee hour","Boardings / employee hour","Revenue hours / employee hour","Revenue miles / employee hour","Admin labor share (%)","Maintenance labor hours / peak vehicle"],
"Fleet & supply":["Peak vehicles","Revenue hours / peak vehicle","Revenue mileage ratio (%)","Total vehicle miles","Deadhead miles","Directional route miles","Actual / scheduled (%)"]
}
PREFERRED={"Boardings / revenue hour":"higher","Boardings / revenue mile":"higher","Passenger miles / revenue mile":"higher","Cost / revenue hour":"lower","Cost / boarding":"lower","Cost / passenger mile":"lower","Cost / revenue mile":"lower","Cost / total vehicle mile":"lower","Net cost / boarding":"lower","Net cost / revenue hour":"lower"}
def compare(f,aid,metrics):
    r=f[f.ntd_id.eq(aid)].iloc[0];p=f[f.ntd_id.ne(aid)]
    out=[]
    for k in metrics:
        if k not in f:continue
        v=r[k];x=p[k].dropna();m=x.median()
        out.append({"KPI":k,"Reference":v,"Peer median":m,"P25":x.quantile(.25),"P75":x.quantile(.75),"Gap (%)":(v/m-1)*100 if pd.notna(v) and pd.notna(m) and m!=0 else np.nan,"Valid peers":len(x),"Direction":PREFERRED.get(k,"context")})
    return pd.DataFrame(out)

def finance_agency(rows):
    d=pd.DataFrame(rows);d=d[~d.ntd_id.duplicated(keep=False)].copy()
    fields={"total_assets":"Total assets","total_liabilities":"Total liabilities","total_current_assets":"Current assets","total_current_liabilities":"Current liabilities","ca_cash_and_cash_equivalents":"Cash","ca_accounts_receivable":"Accounts receivable","ca_current_investments_and":"Current investments","net_position":"Net position","ncl_long_term_debt":"Long-term debt","ncl_long_term_pension":"Pension liabilities","nca_capital_assets":"Capital assets"}
    d=num(d,list(fields)).rename(columns=fields)
    d["Working capital"]=d["Current assets"]-d["Current liabilities"]
    d["Current ratio"]=safe_div(d["Current assets"],d["Current liabilities"])
    d["Liabilities / assets (%)"]=safe_div(d["Total liabilities"],d["Total assets"])*100
    d["Cash / current liabilities"]=safe_div(d["Cash"],d["Current liabilities"])
    d["Capital asset share (%)"]=safe_div(d["Capital assets"],d["Total assets"])*100
    return d[["ntd_id",*fields.values(),"Working capital","Current ratio","Liabilities / assets (%)","Cash / current liabilities","Capital asset share (%)"]]
def funding(rows):
    d=pd.DataFrame(rows);d=num(d,["total"])
    d=d[d.funding_category.ne("Non-Added Revenue")].copy()
    d=d[~d.duplicated(["ntd_id","funding_category","funds_expended_type"],keep=False)]
    return d
