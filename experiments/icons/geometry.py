"""Offline baseline for challenge.py RGB fixtures only. No desktop or input."""
from challenge import sample,score
import struct,zlib,sys

def vote(w,h,rgb):
    if w!=4*h or not 32<=h<=256 or len(rgb)!=3*h*w:return 'X'
    hits=[]
    for slot in range(4):
        columns=[]
        for x in range(slot*h,(slot+1)*h):
            ys=[]
            for y in range(h):
                k=3*(y*w+x)
                r,g,b=rgb[k:k+3]
                if b-r>96 and b-g>45 and g-r>32:ys.append(y)
            if ys:columns.append((x,ys))
        if not columns:continue
        n=len(columns)
        if not .25*h<n<.65*h or columns[-1][0]-columns[0][0]+1!=n: return 'X'
        heights=[len(ys) for x,ys in columns]
        if max(heights)-min(heights)<3:continue
        if any(ys[-1]-ys[0]+1!=len(ys) for x,ys in columns):
            # Downsampling can collapse one rim to a single pixel.
            # Require a centered contiguous hole enclosed by solid columns.
            holes=[i for i,(_,ys) in enumerate(columns) if ys[-1]-ys[0]+1!=len(ys)]
            if (0<holes[0]<=n//2<=holes[-1]<n-1 and
                holes==list(range(holes[0],holes[-1]+1)) and
                all(sum(b>a+1 for a,b in zip(ys,ys[1:]))==1 and
                    ys[0]<h//2<ys[-1] and h//2 not in ys
                    for _,ys in columns[holes[0]:holes[-1]+1])):continue
            return 'X'
        if heights[-1]>heights[0]:continue
        if any(abs(v-(n-i))>2 for i,v in enumerate(heights)):return 'X'
        if any(abs(sum((ys[0],ys[-1]))-h)>2 for x,ys in columns):return 'X'
        hits.append(str(slot+1))
    return hits[0] if len(hits)==1 else 'X'

def trial(start):
    truth,got={},{}
    for i in range(start,start+32):
        data,key=sample(i)
        w,h=struct.unpack('>II',data[16:24])
        buf=zlib.decompress(data[41:-16])
        assert len(buf)==(3*w+1)*h
        rgb=b''.join(buf[j+1:j+1+3*w] for j in range(0,len(buf),3*w+1))
        truth[i]=key
        got[i]=vote(w,h,rgb)
        assert vote(w,h,rgb[:-1])=='X'
        assert vote(w,h,bytes(len(rgb)))=='X'
    report=score(truth,got)
    print(start,report)
    if not report['passed']:sys.exit(1)
if __name__=='__main__':trial(int(sys.argv[1]))

