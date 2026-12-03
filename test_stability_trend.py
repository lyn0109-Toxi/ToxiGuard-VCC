import unittest
from unittest.mock import patch
import numpy as np
from scipy.stats import t
from stability_trend import DEMO,compare,parse,study

class TrendReview(unittest.TestCase):
    def test_exact_upper(self):
        g=parse("batch,month,value\nA,0,1\nA,2,2\nA,4,3\nA,6,4")
        self.assertAlmostEqual(study(g,3.5)[2][0],5)
        self.assertIsNone(study(g,3.5)[1]["A"]["p_value"])
        self.assertIsNone(study(g,4)[3])
    def test_exact_lower(self):
        g=parse("batch,month,value\nA,0,100\nA,3,98\nA,6,96\nA,9,94")
        self.assertAlmostEqual(study(g,95,-1)[2][0],7.5)
    def test_no_extrapolate(self):
        self.assertIsNone(study(parse(DEMO),.60)[2])
    def test_first_batch(self):
        _,_,e,o=study(parse(DEMO),.475)
        self.assertEqual(e[1],"DEMO-B")
        self.assertIsNone(o)
    def test_bounds_independently(self):
        g=parse(DEMO)
        x,y=g["DEMO-B"]
        a=np.column_stack([np.ones(len(x)),x])
        beta=np.linalg.lstsq(a,y,rcond=None)[0]
        sigma=np.linalg.norm(y-a@beta)/np.sqrt(len(x)-2)
        point=np.array([1,12])
        expected=point@beta+t.ppf(.95,len(x)-2)*sigma*np.sqrt(point@np.linalg.inv(a.T@a)@point)
        self.assertAlmostEqual(study(g,.48)[1]["DEMO-B"]["bound"](12),expected,12)
    def test_reject_inputs(self):
        for sample in ("batch,month,value\nA,0,BLQ",DEMO+"\nDEMO-A,0,1",DEMO.replace("DEMO-A,0,0.08","DEMO-A,0,nan")):
            with self.assertRaises(ValueError):parse(sample)
    def test_models_time_order_and_separation(self):
        x,y=parse(DEMO)["DEMO-A"]
        a=compare(x,y,["OLS","Ridge (quadratic)","Random Forest"])
        self.assertEqual([row["n"] for row in a],[3,3,3])
        self.assertTrue(all(row["RMSE"]>=row["MAE"] for row in a))
        self.assertAlmostEqual(compare(x,3+2*x,["OLS"])[0]["RMSE"],0)
    def test_common_window_and_oos(self):
        g=parse(DEMO)
        g["DEMO-A"]=(g["DEMO-A"][0][:-1],g["DEMO-A"][1][:-1])
        h,_,cross,oos=study(g,.43)
        self.assertEqual(h,18)
        self.assertIsNone(cross)
        self.assertEqual(oos,(24,"DEMO-B"))

    def test_recent_holdouts_train_only_on_all_previous_points(self):
        for count in (6, 16, 17, 18):
            x=np.arange(count, dtype=float)
            y=x*x
            calls=[]
            def fake_model(name, train_x, train_y):
                calls.append((name, train_x.copy(), train_y.copy()))
                return lambda z: np.zeros(len(z))
            with patch("stability_trend.model", side_effect=fake_model):
                results=compare(x,y,["OLS","Random Forest"])
            start=max(4,count-12)
            self.assertEqual([r["n"] for r in results],[count-start]*2)
            self.assertAlmostEqual(results[0]["MAE"],float(np.mean(y[start:])))
            self.assertAlmostEqual(results[0]["RMSE"],float(np.sqrt(np.mean(y[start:]**2))))
            for name_index, name in enumerate(("OLS","Random Forest")):
                for offset, i in enumerate(range(start,count)):
                    called_name, train_x, train_y=calls[name_index*(count-start)+offset]
                    self.assertEqual(called_name,name)
                    np.testing.assert_array_equal(train_x,x[:i])
                    np.testing.assert_array_equal(train_y,y[:i])

if __name__=="__main__":unittest.main()
