import copy
import unittest
from receipt_check import assess,parse

def sample(pins,variant):
    return {'stage':'hashes_match_only',**{k:dict(commit=v[variant],tree=v['tree'],sha256=v['sha256'],match=True) for k,v in pins.items()}}

def exercise(pins):
    checked=0
    for v in ('original','review'):
        r=sample(pins,v)
        assert assess(pins,r)==dict(status='RECEIPT_MATCH_ONLY',source=v,installed_verified=False,promote=False)
        for key in pins:
            def fault(change):
                nonlocal checked
                altered=copy.deepcopy(r)
                change(altered)
                assert assess(pins,altered)==dict(status='HOLD',installed_verified=False,promote=False)
                checked+=1
            fault(lambda x:x.pop(key))
            fault(lambda x:x.update(stage='review_required'))
            fault(lambda x:x.update(extra={}))
            fault(lambda x:x[key].update(commit=pins[key]['review' if v=='original' else 'original']))
            for field in r[key]:
                fault(lambda x:x[key].pop(field))
                for value in (False,1,None,'','0'*64,'0'*40,[],{}):
                    fault(lambda x:x[key].update({field:value}))
    return checked

class Check(unittest.TestCase):
    def test_matrix(self):
        pins={str(i):dict(original=str(i)*40,review=str(i+2)*40,tree=str(i+4)*40,sha256=str(i+6)*64) for i in (1,2)}
        self.assertEqual(exercise(pins),160)
        print('2 expected matches and 160 refusals')
    def test_duplicate(self):
        for v in ['{"a":1,"a":2}','{"a":{"b":1,"b":1}}',' '*65537]:
            with self.assertRaises(ValueError):parse(v)
if __name__=='__main__':unittest.main()
