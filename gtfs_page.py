"""Streamlit GTFS analysis UI, separate from annual NTD data."""
from datetime import date, timedelta, datetime, timezone
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt
import pydeck as pdk
from gtfs_data import (snapshot_registry, live_registry, feed_options, download_feed, read_feed, bus_routes, date_bounds, summarize, bft_example, DAYS)

@st.cache_data(ttl=86400,max_entries=2,show_spinner=False)
def registry(live):
    if not live:return snapshot_registry(),'Saved registry'
    try:return live_registry(),'Live registry'
    except Exception:return snapshot_registry(),'Saved registry (live request failed)'
@st.cache_data(ttl=3600,max_entries=5,show_spinner=False)
def feed(url):return download_feed(url)
@st.cache_data(ttl=3600,max_entries=8,show_spinner=False)
def analysis(blob,start,operator=None,route_ids=None):return summarize(read_feed(blob),start,operator,route_ids)

def data_table(d):st.dataframe(d,hide_index=True,use_container_width=True)
def csv(d,name):st.download_button('Download '+name.replace('_',' ')+' CSV',d.to_csv(index=False).encode(),name+'.csv','text/csv',key='gtfs_'+name)
def fmt(x):return 'N/A' if x is None or pd.isna(x) else f'{x:,.1f}' if isinstance(x,(float,np.floating)) else f'{x:,}' if isinstance(x,(int,np.integer)) else str(x)
def cards(a):
    for keys in [['Active routes','Active stops (mapped)','Weekly trips','Weekly scheduled trip-hours'],['Average weekday trips','Saturday trips','Sunday trips','Median origin headway (min)']]:
        for c,k in zip(st.columns(4),keys):c.metric(k,fmt(a[k]))
def plot(d,x,y,order=None):
    st.altair_chart(alt.Chart(d).mark_bar(color='#087e86',cornerRadiusEnd=4).encode(x=alt.X(x+':N',sort=order,title=None),y=alt.Y(y+':Q',title=y),tooltip=[x,alt.Tooltip(y+':Q',format=',.1f')]).properties(height=260),use_container_width=True)

def network(a):
    stops=a['stops'];shapes=a['shapes']
    if stops.empty:st.info('No mappable active stops for this week.');return
    rids=sorted({s['route_id'] for s in shapes});selected=st.multiselect('Highlight route shapes (empty = all)',rids,default=[],key='gtfs_map_routes')
    paths=[s for s in shapes if not selected or s['route_id'] in selected]
    p=stops[['stop_id','stop_lat','stop_lon']+[c for c in ['stop_name'] if c in stops]].copy()
    if 'stop_name' not in p:p['stop_name']=p.stop_id
    p['label']=p.stop_name+' · '+p.stop_id
    layers=[]
    if paths:layers.append(pdk.Layer('PathLayer',paths,get_path='path',get_color=[10,119,129,150],width_min_pixels=2,pickable=False))
    layers.append(pdk.Layer('ScatterplotLayer',p,get_position='[stop_lon,stop_lat]',get_fill_color=[21,49,77,180],get_radius=45,radius_min_pixels=2,pickable=True))
    deck=pdk.Deck(layers=layers,initial_view_state=pdk.ViewState(latitude=float(p.stop_lat.median()),longitude=float(p.stop_lon.median()),zoom=10,pitch=0),map_style='light',tooltip={'text':'{label}'})
    st.pydeck_chart(deck,use_container_width=True,height=480)
    st.caption('Actual GTFS geometry, not a service-area boundary. Stops remain visible for all active routes when shapes are filtered. Route shapes may overlap; no network-mile sum is inferred.')

def render(aid,tos,year,cohort,live):
    st.subheader('GTFS network and scheduled service')
    st.caption(f'NTD report year {year} remains the context for peer selection. GTFS is a distinct, date-specific schedule, not observed NTD service.')
    try:reg,reg_source=registry(live)
    except Exception as e:st.warning(f'GTFS registry unavailable: {e}');reg={'rows':[],'retrieved_at':'unknown'};reg_source='Unavailable'
    st.caption(f'FTA GTFS Weblinks · 2u7n-ub22 · {reg_source} · {reg["retrieved_at"][:10]}')
    opts=feed_options(reg['rows'],aid,tos)
    is_bft=aid=='00018' and tos=='DO'
    choices=(['Saved BFT schedule (Dec 14–20, 2026)'] if is_bft else [])+['Live registered feed','Upload GTFS ZIP']
    source=st.radio('Schedule data source',choices,horizontal=True,key='gtfs_source_'+aid+tos)
    manual=source=='Upload GTFS ZIP';a=None;blob=None;route_ids=None;operator=None;scope_reviewed=False;u=None
    if source.startswith('Saved'):
        a=bft_example();scope_reviewed=True;start=date.fromisoformat(a['start']);st.info('Verified BFT feed example. Select Live registered feed for another available week or to retrieve the latest feed.')
    elif manual:
        f=st.file_uploader('Upload an agency static GTFS ZIP (50 MiB maximum)',type=['zip'],key='gtfs_upload')
        if f:blob=f.getvalue()
    else:
        if not opts:st.warning('No eligible MB/TOS weblink listed. You can upload a verified agency feed instead.')
        else:
            choice=st.selectbox('Registered GTFS link',range(len(opts)),format_func=lambda i:opts[i]['url']);u=opts[choice]['url']
            st.caption('FTA last validation: '+str(opts[choice]['validated'] or 'Not reported')[:10]);st.write(u)
            if opts[choice]['ambiguous'] or len(opts)>1:st.warning('This link is shared across service types/operators/bus modes or is one of multiple links. Individual route scope must be confirmed; the result may be partial.')
            if st.checkbox('Load registered GTFS feed',key='gtfs_load_'+aid+tos):
                try:
                    with st.spinner('Downloading schedule…'):blob=feed(u)
                except Exception as e:st.warning(f'Could not download the registered feed: {e}. Try uploading its ZIP or use the saved BFT example.')
    if blob is not None:
        try:
            t=read_feed(blob);lo,hi=date_bounds(t);ops=t['agency'];r=bus_routes(t)
            multi='agency_id' in r and r.agency_id.nunique()>1
            if multi:
                operator=st.selectbox('GTFS agency identifier (select the matching operator)',sorted(r.agency_id.unique()),key='gtfs_operator');r=bus_routes(t,operator)
            confirmed=manual or multi or len(opts)!=1 or (opts and opts[0]['ambiguous'])
            if confirmed:
                route_ids=st.multiselect('Select only routes that belong to the reference agency and MB service type',r.route_id.tolist(),default=[],format_func=lambda x:x+' · '+str(r.set_index('route_id').loc[x].get('route_long_name','')),key='gtfs_route_scope')
                scope_reviewed=bool(route_ids) and st.checkbox('I confirm the selected routes match the reference agency and MB/TOS (partial feeds are not full agency totals)',key='gtfs_scope_confirm')
            else:scope_reviewed=True
            today=date.today();monday=today-timedelta(days=today.weekday());maxstart=hi-timedelta(days=6)
            if maxstart<lo:raise ValueError('Feed covers fewer than seven calendar days')
            first=lo+timedelta(days=(-lo.weekday())%7);last=maxstart-timedelta(days=maxstart.weekday())
            if first>last:raise ValueError("No complete Monday–Sunday week in feed")
            default=min(max(monday,first),last)
            start=st.date_input('Seven-day analysis start (Monday recommended)',default,min_value=lo,max_value=maxstart,key='gtfs_week_'+aid+tos)
            if start.weekday()!=0:st.warning('Select a Monday so weekday and weekend comparisons align.');return
            if scope_reviewed:
                with st.spinner('Calculating scheduled-service indicators…'):a=analysis(blob,start,operator,tuple(route_ids) if route_ids else None)
                a['source']=u or 'User-uploaded GTFS';a['retrieved_at']=datetime.now(timezone.utc).isoformat();a['partial_scope']=confirmed
        except Exception as e:st.error(f'GTFS processing could not complete: {e}')
    if a is None:return
    st.markdown(f'**Schedule period:** {a["start"]} – {a["end"]}  |  **Calendar range:** {a["feed_start"]} – {a["feed_end"]}')
    if a.get('partial_scope'):st.warning('Manually selected scope; may be partial. Peer benchmarking disabled for this selection.')
    cards(a['summary'])
    tab=st.radio('GTFS analysis',['Service availability','Route detail','Network map','Peer benchmark','Feed details'],horizontal=True,key='gtfs_tab')
    if tab=='Service availability':
        st.subheader('Scheduled service by day');plot(a['daily'],'Day','Trips',DAYS);data_table(a['daily']);csv(a['daily'],'daily_schedule')
        st.subheader('Hourly departure profile');st.altair_chart(alt.Chart(a['hourly']).mark_rect().encode(x=alt.X('Hour:O',title='Service-day hour (24+ = after midnight)'),y=alt.Y('Day:N',sort=DAYS,title=None),color=alt.Color('Departures:Q',scale=alt.Scale(scheme='tealblues')),tooltip=['Day','Hour','Departures']).properties(height=250),use_container_width=True)
        st.caption('Trips are scheduled vehicle trips, not passenger boardings. Hours sum first departure to last arrival, excluding between-trip idle time/deadhead; not an exact NTD VRH equivalent. Nominal frequency trips may be estimates.')
    elif tab=='Route detail':
        st.subheader('Route-level scheduled performance');data_table(a['routes']);csv(a['routes'],'route_schedule');plot(a['routes'],'route_id','Trips')
        st.caption('Median headway uses positive intervals between first departures at the same route, direction and origin; it is not stop-weighted frequency. Daily span runs from first departure to last arrival across a route, and is averaged over active route-days.')
    elif tab=='Network map':network(a)
    elif tab=='Peer benchmark':
        if a.get('partial_scope'):st.info('Choose an unambiguous registered feed or saved BFT example first.');return
        candidates=cohort[cohort.ntd_id.ne(aid)];names=dict(zip(candidates.ntd_id,candidates.agency));selected=st.multiselect('Select up to five NTD peers',list(names),format_func=lambda x:names[x],max_selections=5,key='gtfs_peers')
        st.caption('Live downloads only for chosen peers, on the same seven dates. Shared, multiple or unresolvable feeds are not treated as zero.')
        if selected and st.checkbox('Calculate GTFS comparisons',key='gtfs_compare_go'):
            result=[{'Agency':cohort.loc[cohort.ntd_id.eq(aid),'agency'].iloc[0],'Status':'Reference',**a['summary']}]
            for peer in selected:
                info=feed_options(reg['rows'],peer,tos)
                try:
                    if len(info)!=1 or info[0]['ambiguous']:raise ValueError('No unique MB/TOS feed or shared scope')
                    with st.spinner('Processing '+names[peer]):
                        b=feed(info[0]['url']);t=read_feed(b);r=bus_routes(t)
                        if 'agency_id' in r and r.agency_id.nunique()>1:raise ValueError('Multiple bus operators; manual scope required')
                        z=analysis(b,date.fromisoformat(a['start']));result.append({'Agency':names[peer],'Status':'Comparable schedule',**z['summary']})
                except Exception as e:result.append({'Agency':names[peer],'Status':str(e)})
            d=pd.DataFrame(result);data_table(d);csv(d,'peer_schedule_comparison');k=st.selectbox('Chart indicator',list(a['summary']));plot(d.dropna(subset=[k]),'Agency',k)
    else:
        st.subheader('Feed provenance');st.write('Source:',a.get('source','Registered GTFS'));st.write('Retrieved / processed:',a.get('retrieved_at','Unknown'));st.code(a['sha256']);data_table(pd.DataFrame(a['feed_info']));data_table(pd.DataFrame([a['summary']]));csv(pd.DataFrame([{'ntd_id':aid,'tos':tos,'week_start':a['start'],'week_end':a['end'],'sha256':a['sha256'],**a['summary']}]),'agency_schedule_kpis')
    st.caption('Route type 3 and extended bus types 700–716, excluding rail replacement and demand-response codes are screened against the NTD MB registry; GTFS alone does not distinguish every NTD service mode or DO/PT. Only static schedules are analyzed, not realtime or actual passenger trips.')
