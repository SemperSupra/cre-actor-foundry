import unittest
from uplift_contract import *
S="a"*64; T="b"*64; E="c"*64
def trace(p,last=6):
    sem={k:digest(k) for k in p.required}
    vals=[{"identified_format":p.source_format,"protected":False},sem,{},{**sem},{k:"equal" for k in p.required},{"open":True,"edit":True,"resave":True,"reopen":True,"repair_prompt":False,"semantic_recheck":True}]
    out=[]
    for i,stage in enumerate(STAGES[:last]):
        out.append(dict(plan_id=p.plan_id,stage=stage,source_sha=S,target_sha=None if i<2 else T,result="pass",evidence_sha=E,previous=digest(out[-1]) if out else None,observations=vals[i]))
    return out
class Contract(unittest.TestCase):
    def test_routes(self):
        for a,b in PAIRS.items():
            p=plan(S,a,b);self.assertEqual(p,plan(S,a,b))
            self.assertEqual(evaluate(p,trace(p,5))["status"],"SEMANTIC_PASS_NATIVE_HOLD")
            self.assertEqual(evaluate(p,trace(p))["status"],"NATIVE_EVIDENCE_PASS")
            self.assertFalse(evaluate(p,trace(p))["replace_original"])
    def test_retry(self):
        p=plan(S,"doc","docx");r=trace(p,5)
        self.assertEqual(evaluate(p,r),evaluate(p,r[:1]+r))
        with self.assertRaises(ValueError):evaluate(p,r+[{**r[0],"evidence_sha":"d"*64}])
    def test_protected(self):
        self.assertEqual(evaluate(plan(S,"doc","docx",protected=True),[])["status"],"PRESERVE_ONLY")
    def test_mutations(self):
        p=plan(S,"doc","docx")
        for idx,key,val in [(0,"source_sha",T),(0,"observations",{}),(2,"target_sha",S),(3,"target_sha",S),(4,"observations",{}),(5,"observations",{"open":True}),(3,"previous",None),(0,"plan_id",E)]:
            r=trace(p);r[idx][key]=val
            with self.assertRaises(ValueError):evaluate(p,r)
        r=trace(p);r[3]["observations"]["tables"]="f"*64;r[4]["previous"]=digest(r[3])
        with self.assertRaises(ValueError):evaluate(p,r)
        r=trace(p,4);r[-1]["result"]="fail";self.assertEqual(evaluate(p,r)["status"],"REJECTED")
        r=trace(p,4);r[-1]["result"]="hold";self.assertEqual(evaluate(p,r)["status"],"HOLD")
    def test_wrong_route(self):
        with self.assertRaises(ValueError):plan(S,"doc","pdf")
if __name__=="__main__":unittest.main(verbosity=2)
