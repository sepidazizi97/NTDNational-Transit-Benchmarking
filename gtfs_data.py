"""GTFS schedule processing. No persistent raw-feed storage; explicit scope and dates."""
from datetime import date, timedelta, datetime, timezone
from io import BytesIO
import hashlib, json, math, re, zipfile, socket, ipaddress
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
import numpy as np
import pandas as pd
REGISTRY='https://data.transportation.gov/resource/2u7n-ub22.json'
BFT_URL='https://myride.bft.org/Static/google_transit.zip'
DAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
MAX_ZIP=50*1024*1024
MAX_UNPACK=250*1024*1024

def registry_rows(ids):
    ids=sorted(set(ids))
    if not ids or not all(re.fullmatch(r'\d{5}',i) for i in ids):raise ValueError('Invalid NTD identifier')
    rows=[]
    for i in range(0,len(ids),30):
        clause='ntd_id in ('+','.join("'"+x+"'" for x in ids[i:i+30])+')'
        offset=0
        while True:
            url=REGISTRY+'?'+urlencode({'$where':clause,'$limit':1000,'$offset':offset,'$order':':id'})
            with urlopen(Request(url,headers={'User-Agent':'MB-Bench/3.0'}),timeout=20) as r:batch=json.load(r)
            rows.extend(batch)
            if len(batch)<1000:break
            offset+=1000
    return rows

def link(r):
    v=r.get('weblink','');return (v.get('url','') if isinstance(v,dict) else str(v or '')).strip()
def feed_options(rows,aid,tos):
    matches=[r for r in rows if str(r.get('ntd_id','')).zfill(5)==aid]
    urls={link(r) for r in matches if r.get('mode')=='MB' and r.get('tos')==tos and link(r) and str(r.get('waived','')).lower() not in ('true','1')}
    out=[]
    for u in sorted(urls):
        shared=[r for r in rows if link(r)==u and (str(r.get('ntd_id','')).zfill(5)!=aid or (r.get('mode') in ('MB','CB','RB','TB','DR','VP','JT','PB') and (r.get('mode')!='MB' or r.get('tos')!=tos)))]
        out.append({'url':u,'ambiguous':bool(shared),'validated':next((r.get('new_date_validated','') for r in matches if link(r)==u),'')})
    return out

def public_url(u):
    p=urlsplit(u)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.port not in (None,80,443):raise ValueError('Only public HTTP(S) feed URLs are supported')
    # Reject local/private destinations and validate redirects too.
    for a in socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=='https' else 80),type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(a[4][0]).is_global:raise ValueError('Non-public feed destination')
    return u
class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        public_url(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
def download_feed(url):
    public_url(url)
    with build_opener(PublicRedirect()).open(Request(url,headers={'User-Agent':'MB-Bench/3.0'}),timeout=25) as r:
        b=r.read(MAX_ZIP+1)
    if len(b)>MAX_ZIP:raise ValueError('Feed exceeds 50 MiB; try a smaller agency-specific ZIP')
    return b

def read_feed(blob):
    if len(blob)>MAX_ZIP:raise ValueError('Feed exceeds 50 MiB')
    tables={}
    with zipfile.ZipFile(BytesIO(blob)) as z:
        if sum(i.file_size for i in z.infolist())>MAX_UNPACK:raise ValueError('Uncompressed feed exceeds 250 MiB')
        for k in ['agency','routes','stops','trips','stop_times','calendar','calendar_dates','frequencies','shapes','feed_info']:
            matches=[i for i in z.infolist() if i.filename.rsplit('/',1)[-1]==k+'.txt']
            if len(matches)>1:raise ValueError('Duplicate '+k+'.txt')
            if matches:
                with z.open(matches[0]) as f:tables[k]=pd.read_csv(f,dtype=str,keep_default_na=False,encoding='utf-8-sig')
    for k,cols in {'agency':['agency_name'],'routes':['route_id','route_type'],'stops':['stop_id','stop_lat','stop_lon'],'trips':['trip_id','route_id','service_id'],'stop_times':['trip_id','stop_id','stop_sequence','arrival_time','departure_time']}.items():
        if k not in tables or not set(cols)<=set(tables[k]):raise ValueError('Missing required '+k+' fields')
    if not ('calendar' in tables or 'calendar_dates' in tables):raise ValueError('Missing service calendar')
    for k,id in [('routes','route_id'),('trips','trip_id'),('stops','stop_id')]:
        if tables[k][id].duplicated().any():raise ValueError('Duplicate '+id)
    tables['_sha']=hashlib.sha256(blob).hexdigest()
    return tables

def date_bounds(t):
    starts=[];ends=[]
    if 'calendar' in t and not t['calendar'].empty:
        starts+=list(t['calendar'].start_date);ends+=list(t['calendar'].end_date)
    if 'calendar_dates' in t:
        starts+=list(t['calendar_dates'].date);ends+=list(t['calendar_dates'].date)
    dates=lambda x:pd.to_datetime(pd.Series(x),format='%Y%m%d',errors='coerce').dropna()
    a,b=dates(starts),dates(ends)
    if a.empty or b.empty:raise ValueError('No valid service dates')
    return a.min().date(),b.max().date()
def active_services(t,d):
    s=set();ds=d.strftime('%Y%m%d')
    if 'calendar' in t:
        c=t['calendar'];s=set(c.loc[(c.start_date<=ds)&(c.end_date>=ds)&c[DAYS[d.weekday()].lower()].eq('1'),'service_id'])
    if 'calendar_dates' in t:
        c=t['calendar_dates'];c=c[c.date.eq(ds)];s|=set(c.loc[c.exception_type.eq('1'),'service_id']);s-=set(c.loc[c.exception_type.eq('2'),'service_id'])
    return s

def seconds(v):
    p=v.str.extract(r'^(\d{1,3}):([0-5]\d):([0-5]\d)$').apply(pd.to_numeric,errors='coerce');return p[0]*3600+p[1]*60+p[2]
def bus_routes(t,operator=None,route_ids=None):
    r=t['routes'];r=r[r.route_type.eq('3')|(pd.to_numeric(r.route_type,errors='coerce').between(700,716)&~r.route_type.isin(['714','715']))].copy()
    if operator is not None:
        if 'agency_id' not in r:raise ValueError('Feed does not identify route operator')
        r=r[r.agency_id.eq(operator)]
    if route_ids is not None:r=r[r.route_id.isin(route_ids)]
    if r.empty:raise ValueError('No bus routes in selected scope')
    return r

def summarize(t,start,operator=None,route_ids=None):
    if start.weekday()!=0:raise ValueError("Analysis must start on Monday")
    end=start+timedelta(days=6);lo,hi=date_bounds(t)
    if start<lo or end>hi:raise ValueError(f'Full seven-day week outside feed dates ({lo} to {hi})')
    r=bus_routes(t,operator,route_ids);tr=t['trips'][t['trips'].route_id.isin(r.route_id)].copy()
    st=t['stop_times'][t['stop_times'].trip_id.isin(tr.trip_id)].copy();st['seq']=pd.to_numeric(st.stop_sequence,errors='coerce')
    if st.seq.isna().any():raise ValueError('Invalid stop sequence')
    st=st.sort_values(['trip_id','seq']);st['arr']=seconds(st.arrival_time);st['dep']=seconds(st.departure_time)
    f=st.drop_duplicates('trip_id')[['trip_id','stop_id','dep']].rename(columns={'stop_id':'origin','dep':'start'})
    l=st.drop_duplicates('trip_id',keep='last')[['trip_id','arr']].rename(columns={'arr':'end'})
    tr=tr.merge(f,on='trip_id',how='left').merge(l,on='trip_id',how='left');tr['runtime']=(tr.end-tr.start).where(tr.end>=tr.start)
    if 'direction_id' not in tr:tr['direction_id']=''
    freq=t.get('frequencies',pd.DataFrame());freq_ids=set(freq.trip_id) if not freq.empty else set();freq=freq[freq.trip_id.isin(tr.trip_id)].copy() if not freq.empty else freq
    if not freq.empty:
        freq['a']=seconds(freq.start_time);freq['b']=seconds(freq.end_time);freq['h']=pd.to_numeric(freq.headway_secs,errors='coerce')
        if (~(freq.a.notna()&freq.b.gt(freq.a)&freq.h.gt(0))).any():raise ValueError('Invalid frequencies.txt interval')
    allruns=[];daily=[];active_ids=set();by_hour=[]
    for i in range(7):
        d=start+timedelta(days=i);dt=tr[tr.service_id.isin(active_services(t,d))];active_ids.update(dt.trip_id)
        runs=dt[~dt.trip_id.isin(freq_ids)].copy();runs['nominal']=False
        if not freq.empty:
            ex=[]
            for x in freq.merge(dt,on='trip_id').to_dict('records'):
                count=math.ceil((x['b']-x['a'])/x['h'])
                if count>5000 or len(ex)+count>200000:raise ValueError('Frequency expansion exceeds processing limit')
                for k in range(count):
                    y=x.copy();y['start']=x['a']+k*x['h'];y['end']=y['start']+y['runtime'];y['nominal']=x.get('exact_times','0')!='1';ex.append(y)
            if ex:runs=pd.concat([runs,pd.DataFrame(ex)],ignore_index=True)
        runs['date']=d.isoformat();runs['day']=DAYS[i];allruns.append(runs)
        hours=runs.runtime.sum(min_count=len(runs))/3600 if len(runs) else 0.0
        daily.append({'Date':d.isoformat(),'Day':DAYS[i],'Trips':len(runs),'Scheduled trip-hours':hours,'Runtime-covered trips':int(runs.runtime.notna().sum()),'Nominal frequency trips':int(runs.nominal.sum())})
        h=(runs.start//3600).dropna().astype(int).value_counts()
        by_hour.extend({'Day':DAYS[i],'Hour':j,'Departures':int(h.get(j,0))} for j in range(max(24,int(h.index.max()+1) if len(h) else 24)))
    runs=pd.concat(allruns,ignore_index=True);daily=pd.DataFrame(daily)
    active_st=st[st.trip_id.isin(active_ids)].copy()
    # Regular pickup/dropoff permitted or request-based; exclude pass-through points.
    if 'pickup_type' in active_st and 'drop_off_type' in active_st:active_st=active_st[~(active_st.pickup_type.eq('1')&active_st.drop_off_type.eq('1'))]
    stops=t['stops'][t['stops'].stop_id.isin(active_st.stop_id)].copy()
    for col in ['stop_lat','stop_lon']:stops[col]=pd.to_numeric(stops[col],errors='coerce')
    stops=stops[stops.stop_lat.between(-90,90)&stops.stop_lon.between(-180,180)]
    # Headways are departure intervals at common route/direction/origin, not across branches with different origins.
    valid=runs.dropna(subset=['start','origin']).sort_values(['date','route_id','direction_id','origin','start']).copy()
    valid['gap']=valid.groupby(['date','route_id','direction_id','origin']).start.diff()/60
    gaps=valid[valid.gap.gt(0)]
    spans=runs.groupby(['date','route_id']).agg(first=('start','min'),last=('end','max'));spans['span']=(spans['last']-spans['first'])/3600
    rt=runs.groupby('route_id').agg(Trips=('trip_id','size'),Hours=('runtime',lambda s:s.sum(min_count=len(s))/3600),**{'Mean runtime (min)':('runtime',lambda s:s.mean()/60)}).reset_index()
    rt=rt.merge(gaps.groupby('route_id').gap.median().rename('Median origin headway (min)'),on='route_id',how='left').merge(spans.groupby('route_id').span.mean().rename('Mean daily span (h)'),on='route_id',how='left')
    names=r[['route_id']+[x for x in ['route_short_name','route_long_name'] if x in r]];rt=rt.merge(names,on='route_id',how='left')
    shapes=[]
    if 'shapes' in t and 'shape_id' in runs:
        sh=t['shapes'][t['shapes'].shape_id.isin(runs.shape_id.dropna())].copy()
        for c in ['shape_pt_lat','shape_pt_lon','shape_pt_sequence']:sh[c]=pd.to_numeric(sh[c],errors='coerce')
        sh=sh.dropna(subset=['shape_pt_lat','shape_pt_lon','shape_pt_sequence']);sh=sh[sh.shape_pt_lat.between(-90,90)&sh.shape_pt_lon.between(-180,180)]
        rs=runs[['shape_id','route_id']].drop_duplicates('shape_id').set_index('shape_id').route_id.to_dict()
        shapes=[{'shape_id':sid,'route_id':rs[sid],'path':g.sort_values('shape_pt_sequence')[['shape_pt_lon','shape_pt_lat']].values.tolist()} for sid,g in sh.groupby('shape_id') if len(g)>1]
    wd=daily.iloc[:5].Trips.mean(); sat=daily.iloc[5].Trips; sun=daily.iloc[6].Trips
    summary={'Active routes':int(runs.route_id.nunique()),'Active stops (mapped)':len(stops),'Weekly trips':int(len(runs)),'Weekly scheduled trip-hours':daily['Scheduled trip-hours'].sum(min_count=7),'Average weekday trips':wd,'Saturday trips':int(sat),'Sunday trips':int(sun),'Weekend / weekday trips (%)':(sat+sun)/2/wd*100 if wd else np.nan,'Median origin headway (min)':gaps.gap.median(),'Mean route-day span (h)':spans.span.mean(),'Mean trip runtime (min)':runs.runtime.mean()/60,'Nominal frequency trips':int(runs.nominal.sum()),'Runtime coverage (%)':100*runs.runtime.notna().mean() if len(runs) else np.nan}
    return {'summary':summary,'daily':daily,'routes':rt,'hourly':pd.DataFrame(by_hour),'stops':stops,'shapes':shapes,'sha256':t['_sha'],'start':str(start),'end':str(end),'feed_start':str(lo),'feed_end':str(hi),'feed_info':t.get('feed_info',pd.DataFrame()).to_dict('records')}

from pathlib import Path
import gzip
DATA=Path(__file__).parent/'data'
def snapshot_registry():
    with gzip.open(DATA/'gtfs_registry.json.gz','rt') as f:return json.load(f)
def live_registry():
    rows=[]
    while True:
        u=REGISTRY+'?'+urlencode({'$limit':1000,'$offset':len(rows),'$order':':id'})
        with urlopen(Request(u,headers={'User-Agent':'MB-Bench/3.0'}),timeout=20) as r:b=json.load(r)
        rows.extend(b)
        if len(b)<1000:break
        if len(rows)>30000:raise ValueError('Registry exceeds expected size')
    return {'retrieved_at':datetime.now(timezone.utc).isoformat(),'rows':rows}
def save_summary(a,path):
    import math
    def clean(x):
        if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
        if isinstance(x,list):return [clean(v) for v in x]
        if isinstance(x,np.generic):return clean(x.item())
        if isinstance(x,float) and not math.isfinite(x):return None
        return x
    payload={k:(json.loads(v.to_json(orient='records')) if isinstance(v,pd.DataFrame) else v) for k,v in a.items()}
    with gzip.open(path,'wt',encoding='utf-8') as f:json.dump(clean(payload),f,allow_nan=False)
def bft_example():
    with gzip.open(DATA/'gtfs_bft_example.json.gz','rt') as f:a=json.load(f)
    for k in ['daily','routes','hourly','stops']:a[k]=pd.DataFrame(a[k])
    return a
