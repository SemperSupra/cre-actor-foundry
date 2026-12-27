"""Synthetic input admission model. No input APIs, screen access or network."""
import sys
class Seat:
    def __init__(self,capacity):
        if type(capacity)!=int or not 0<=capacity<=256:raise ValueError()
        self.capacity=capacity
        self.generation=0
        self.revoke()
    def revoke(self):
        self.generation+=1
        self.owner=None
        self.contacts=set()
        self.seq=0
    def claim(self,actor):
        if actor not in ('human','agent','automation'):return None
        if self.owner and actor!='human':return None
        self.revoke()
        self.owner=actor
        return actor,self.generation
    def frame(self,token,sequence,contacts,focused=True):
        if focused is not True:
            self.revoke()
            return False
        if not self.owner or token!=(self.owner,self.generation):return False
        if (type(sequence)!=int or sequence!=self.seq+1 or type(contacts)!=list or
            len(contacts)>self.capacity or any(type(c)!=int or not 0<=c<256 for c in contacts)
            or len(set(contacts))!=len(contacts)):
            self.revoke()
            return False
        self.contacts=set(contacts)
        self.seq=sequence
        return True
if __name__=='__main__':
    for n in range(1,11):
        s=Seat(n)
        t=s.claim('agent')
        assert s.frame(t,1,list(range(n)))
        if sys.argv[1]=='handover':
            assert not s.claim('automation')
            h=s.claim('human')
            assert not s.contacts and not s.frame(t,2,[0])
            assert s.frame(h,1,[0]) and not s.frame(h,2,[],False)
            assert not s.frame(h,2,[])
        else:
            assert not s.frame(t,2,list(range(n+1)))
            for invalid in [[1,1],[True],[-1],[256]]:
                assert not s.frame(s.claim('automation'),1,invalid)
            t=s.claim('agent')
            assert s.frame(t,1,[1]) and not s.frame(t,1,[1])
    print('PASS synthetic capacities 1..10',sys.argv[1])
