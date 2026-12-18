import unittest
from mb_data import *
from advanced import *
class AdvancedTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  r=attach_service(prepare(snapshot('metrics')['rows']),snapshot('service')['rows']);cls.p=r[(r.report_year==2025)&(r.type_of_service=='DO')];cls.sets={k:snapshot(k)['rows'] for k in ['expenses','types','capital','capitaluse','workforce']}
 def test_geography(self):
  r=self.p[self.p.ntd_id.eq('00018')].iloc[0];self.assertEqual(r.primary_uza_population,255401);self.assertEqual(r['Reported service-area population'],290240);self.assertEqual(r['Reported service-area square miles'],625);self.assertAlmostEqual(r['Service-area density'],464.384)
 def test_peer_models(self):
  for m in MODELS:
   r,p,_,_,cols=advanced_peers(self.p,'00018',model=m);self.assertEqual(len(p),15);self.assertNotIn('00018',p.ntd_id.values);self.assertTrue(p.Distance.is_monotonic_increasing);self.assertTrue(p[cols].gt(0).all().all());self.assertTrue(p.reporter_type.eq(r.reporter_type).all());self.assertTrue(p.type_of_service.eq('DO').all())
 def test_finance(self):
  f=wide_benchmark(self.p,self.sets);r=f[f.ntd_id.eq('00018')].iloc[0];self.assertEqual(r['Operating expenses'],33003752);self.assertGreater(r['Capital expenditures'],0);self.assertGreater(r['Labor hours'],0);self.assertAlmostEqual(r['Net operating cost'],r['Operating expenses']-r['Fare revenue']);self.assertEqual(len(f),len(self.p));self.assertEqual(len(compare(f,'00018',['Operating expenses'])),1)
 def test_balance_sheet(self):
  r=finance_agency(snapshot('finances')['rows']).set_index('ntd_id').loc['00018'];self.assertEqual(r['Working capital'],121998041-5934484);self.assertGreater(r['Current ratio'],1)
 def test_funding(self):
  d=funding(snapshot('revenue')['rows']);self.assertFalse(d.duplicated(['ntd_id','funding_category','funds_expended_type']).any());self.assertEqual(len(d[d.ntd_id.eq('00018')]),12)
if __name__=='__main__':unittest.main()
