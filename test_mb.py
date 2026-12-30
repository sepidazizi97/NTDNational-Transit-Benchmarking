import unittest
from mb_data import *
class Tests(unittest.TestCase):
 def setUp(self):
  self.raw=prepare(snapshot("metrics")["rows"])
  self.pop=attach_service(self.raw,snapshot("service")["rows"])
  self.p=self.pop[(self.pop.report_year==2025)&(self.pop.type_of_service=="DO")]
 def test_scope(self):
  self.assertTrue(self.raw["mode"].eq("MB").all());self.assertFalse(self.raw.duplicated(KEY).any())
  self.assertGreater(self.raw.ntd_id.nunique(),1000)
 def test_duplicate(self):
  self.assertGreater(self.raw["Ambiguous grain"].sum(),0)
  self.assertTrue(self.raw.loc[self.raw["Ambiguous grain"],"Boardings"].isna().all())
 def test_bft(self):
  t,p,n,e=peer_selection(self.p,"00018")
  self.assertEqual(t["Boardings"],2846477)
  self.assertEqual(len(p),15);self.assertNotIn("00018",p.ntd_id.values)
  self.assertIn("Salem",p.iloc[0].agency)
  self.assertTrue(pd.isna(t["Passenger miles"]))
  self.assertAlmostEqual(t["Cost / revenue hour"],33003752/226160)
 def test_composite(self):
  s=score(self.p[self.p.reporter_type=="Full Reporter"])
  self.assertGreater(len(s),3);self.assertTrue(s.TCPI.between(0,100).all())
  self.assertNotIn("00018",s.ntd_id.values)
 def test_other_agency(self):
  t,p,_,_=peer_selection(self.p,"00001")
  self.assertEqual(t.ntd_id,"00001");self.assertNotIn("00001",p.ntd_id.values)
 def test_service(self):
  self.assertEqual(len(self.pop),len(self.raw))
if __name__=="__main__":unittest.main()
