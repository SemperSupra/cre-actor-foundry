"""Measure coverage separately from incorrect proposals on synthetic RGB icons."""
from geometry import sample,vote,struct,zlib
import sys
def resample(img,w,h,n):
    x=[3*min(w-1,int((i+.5)*h/n)) for i in range(4*n)]
    rows=[]
    for y in range(n):
        pos=int((y+.5)*h/n)*w*3
        rows.append(b''.join(img[pos+i:pos+i+3] for i in x))
    return b''.join(rows)
def run(kind):
    ok=bad=miss=decline=0
    for i in range(2000,2032) if len(sys.argv)==2 else range(3504,3536):
        data,key=sample(i)
        w,h=struct.unpack('>II',data[16:24])
        buf=zlib.decompress(data[41:-16])
        img=b''.join(buf[j+1:j+1+3*w] for j in range(0,len(buf),3*w+1))
        for factor in (.75,1,1.25,1.5):
            n=int(h*factor)
            pixels=resample(img,w,h,n)
            if kind=='quantized':
                pixels=pixels.translate(bytes(i&224 for i in range(256)))
            answer=vote(4*n,n,pixels)
            if answer=='X':
                if key=='X':decline+=1
                else:miss+=1
            elif answer==key:ok+=1
            else:bad+=1
    print(kind,'correct picks',ok,'correct abstentions',decline,'missed',miss,'wrong picks',bad)
    assert bad==0 and decline==64 and ok==64 and miss==0
if __name__=='__main__':run(sys.argv[1])

