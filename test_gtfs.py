import unittest
from datetime import date
from io import BytesIO
import zipfile
import pandas as pd
from gtfs_data import *

def fixture(frequency=False):
    files={'agency':'agency_id,agency_name\na,Test\n','routes':'route_id,agency_id,route_type,route_short_name\nr,a,3,R\nrail,a,2,Rail\n','stops':'stop_id,stop_lat,stop_lon\ns1,45,-120\ns2,45.1,-120.1\n','trips':'route_id,service_id,trip_id,direction_id\nr,w,t1,0\nr,w,t2,0\nrail,w,t3,0\n','stop_times':'trip_id,stop_id,stop_sequence,arrival_time,departure_time\nt1,s1,1,08:00:00,08:00:00\nt1,s2,2,08:30:00,08:30:00\nt2,s1,1,09:00:00,09:00:00\nt2,s2,2,09:30:00,09:30:00\nt3,s1,1,09:00:00,09:00:00\nt3,s2,2,09:30:00,09:30:00\n','calendar':'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nw,1,1,1,1,1,0,0,20261214,20261220\n','calendar_dates':'service_id,date,exception_type\nw,20261219,1\nw,20261215,2\n'}
    if frequency:files['frequencies']='trip_id,start_time,end_time,headway_secs,exact_times\nt1,08:00:00,09:00:00,900,0\n'
    b=BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for k,v in files.items():z.writestr(k+'.txt',v)
    return b.getvalue()
class GTFS(unittest.TestCase):
 def test_schedule(self):
  a=summarize(read_feed(fixture()),date(2026,12,14));self.assertEqual(a['daily'].Trips.tolist(),[2,0,2,2,2,2,0]);self.assertEqual(a['summary']['Weekly trips'],10);self.assertEqual(a['summary']['Active routes'],1);self.assertEqual(a['summary']['Weekly scheduled trip-hours'],5);self.assertEqual(a['summary']['Median origin headway (min)'],60)
 def test_frequency(self):
  a=summarize(read_feed(fixture(True)),date(2026,12,14));self.assertEqual(a['summary']['Weekly trips'],25);self.assertEqual(a['summary']['Nominal frequency trips'],20);self.assertEqual(a['summary']['Median origin headway (min)'],15)
 def test_date(self):
  t=read_feed(fixture());self.assertRaises(ValueError,summarize,t,date(2026,12,15));self.assertRaises(ValueError,summarize,t,date(2026,12,21))
 def test_bft_snapshot(self):
  a=bft_example();self.assertEqual(a['summary']['Weekly trips'],8455);self.assertEqual(a['summary']['Active routes'],30);self.assertEqual(a['daily'].Trips.sum(),8455);self.assertEqual(len(a['sha256']),64)
 def test_registry(self):
  rows=snapshot_registry()['rows'];o=feed_options(rows,'00018','DO');self.assertTrue(o);self.assertEqual(o[0]['url'],BFT_URL)
  shared=[{'ntd_id':'00018','mode':'MB','tos':'DO','weblink':{'url':BFT_URL}},{'ntd_id':'00018','mode':'MB','tos':'PT','weblink':{'url':BFT_URL}}];self.assertTrue(feed_options(shared,'00018','DO')[0]['ambiguous'])
if __name__=='__main__':unittest.main()
