import unittest
import pandas as pd
from ntd import *
class TestBFT(unittest.TestCase):
    def setUp(self):
        self.data=read_snapshot()
        self.raw=prepare_metrics(self.data["metrics"]["rows"])
    def test_grain(self):
        self.assertFalse(self.raw.duplicated(KEY).any())
        self.assertEqual(set(self.raw.report_year),{2022,2023,2024,2025})
        self.assertEqual(len(self.raw),16)
    def test_totals(self):
        a=summarize(self.raw,["report_year"]).set_index("report_year").loc[2025]
        self.assertEqual(a["Boardings"],3624889)
        self.assertEqual(a["Revenue hours"],451926)
        self.assertEqual(a["Operating expenses ($)"],59885311)
        self.assertAlmostEqual(a["Boardings / revenue hour"],3624889/451926)
    def test_duplicate(self):
        rows=self.data["metrics"]["rows"]
        with self.assertRaises(ValueError): prepare_metrics(rows+[rows[0]])
    def test_missing(self):
        r=self.raw[self.raw.report_year.eq(2025)].copy()
        r.loc[r.index[0],"Boardings"]=float("nan")
        a=summarize(r,["report_year"]).iloc[0]
        self.assertTrue(pd.isna(a["Boardings"]))
        self.assertTrue(pd.isna(a["Cost / boarding ($)"]))
    def test_zero(self):
        r=self.raw.iloc[[0]].copy()
        r["Revenue hours"]=0
        self.assertTrue(pd.isna(summarize(r,["report_year"]).iloc[0]["Boardings / revenue hour"]))
    def test_flag(self):
        rows=[dict(r) for r in self.data["metrics"]["rows"]]
        rows[0]["unlinked_passenger_trips_1"]="Y"
        x=prepare_metrics(rows,True)
        self.assertEqual(x.Boardings.isna().sum(),1)
    def test_other_sources(self):
        for key,(_,id_field,_) in DATASETS.items():
            self.assertTrue(all(r[id_field]==NTD_ID for r in self.data[key]["rows"]))
if __name__=="__main__": unittest.main()
