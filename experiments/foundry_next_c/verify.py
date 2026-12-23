"""Data-only verifier; no imports of the producer or actor."""
import hashlib,json,sys
from pathlib import Path
def demand(ok,msg):
    if not ok: raise ValueError(msg)
def verify(report):
    demand(report["retired"] is True and report["events"]==["RESUME","STOP"],"retirement")
    windows=events=unknown=queries=kills=effects=0
    before=0
    for item in report["rows"]:
        row=item["row"];wire=bytes.fromhex(row["wire"]);tap=bytes.fromhex(row["tap"])
        n=row["n"];epoch=row["key"][-1]
        demand(row["key"][:-2]==report["identity"] and row["before"]==before and len(tap)==3*n,"identity/extent")
        pos=0;ds=[];markers=[]
        for i in range(n):
            demand(wire[pos:pos+3]==bytes([253,epoch,(252+i)%256]),"frame")
            pos+=3
            if wire[pos:pos+3]==b"B\x01I": marker=1;pos+=3
            elif wire[pos:pos+2]==b"\x00I": marker=0;pos+=2
            else:raise ValueError("wire payload")
            a,b,c=tap[i*3:i*3+3]
            d=(c-before)%256
            demand(a==epoch and b==marker and d in (0,1) and d<=marker,"tap")
            before+=d;ds.append(d);markers.append(marker)
        demand(pos==len(wire) and before==row["after"] and
            row["values"]==row["witness"]==[sum(markers),sum(ds)],"aggregate")
        demand(row["original"][0]==row["key"] and row["original"][1][0][1]==row["tap"],"retained original")
        windows+=1;events+=n
        if report["lane"] in ("inv01","g4c"):
            # Oracle derives shape from raw sequence, not actor implementation.
            truth="unknown"
            if all(markers) and 0<sum(ds)<n:
                a=ds[0];b=1-a
                if any(ds==[a]*j+[b]*(n-j) for j in range(1,n)):truth="block"
                elif ds==[(a+i)%2 for i in range(n)]:truth="alternating"
            demand(item["truth"]==item["final"]["decision"]==truth,"disposition")
            demand(item["first_input"]=={"n":n,"aggregate":[sum(markers),sum(ds)]},"blind first input")
            if all(markers) and 0<sum(ds)<n:
                demand(item["first"]["decision"]=="request" and item["second"]==item["final"],"active query");queries+=1
            if truth!="unknown":demand(item["final"]["first"]==ds[0],"phase")
            else:unknown+=1
        elif report["lane"]=="g5c":
            k=json.dumps(row["key"],sort_keys=True,separators=(",",":"))
            v=hashlib.sha256(json.dumps(row,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            demand(item["key"]==k and item["digest"]==v and item["exits"]==[-9,-9] and len(set(item["pids"]))==2,"loss receipt")
            prior=[[k,v]] if item["phase"]=="after" else []
            final=[[k,v]] if item["mode"]=="current" or prior else []
            demand(item["prior"]==prior and item["final"]==final,"effect conservation")
            want=["existing" if prior else "applied","existing","conflict"] if item["mode"]=="current" else ["unknown"]
            demand(item["outcomes"]==want,"retry");kills+=2;effects+=len(final)
    expected={"inv01":15,"g4c":19,"g5c":6,"cust":3}
    demand(windows==expected[report["lane"]],"coverage")
    return dict(lane=report["lane"],windows=windows,events=events,queries=queries,unknown=unknown,kills=kills,effects=effects)
if __name__=="__main__":
    raw=Path(sys.argv[1]).read_bytes()
    if len(sys.argv)>2:demand(hashlib.sha256(raw).hexdigest()==sys.argv[2],"transport digest")
    r=json.loads(raw)
    if len(sys.argv)>3:demand(r["run"]==sys.argv[3] and r["checkout"]==sys.argv[4],"scope")
    result=verify(r)
    controls=0
    for field in ("wire","tap","key"):
        b=json.loads(raw);row=b["rows"][0]["row"]
        if field=="key":row[field][-1]+=1
        else:row[field]="00"
        try:verify(b)
        except (ValueError,TypeError,IndexError):controls+=1
        else:raise ValueError("accepted corrupt "+field)
    result.update(digest=hashlib.sha256(raw).hexdigest(),controls=controls)
    print(json.dumps(result,sort_keys=True))
