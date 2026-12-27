"""Read one surface_v1 aggregate from stdin. Never echo invalid records."""
import json,re,sys

def parse(line):
    m=re.fullmatch(r'surface_v1 samples=(\d{1,20}) fetch_total_us=(\d{1,39}) draw_total_us=(\d{1,39}) max_cycle_us=(\d{1,39})',line)
    if not m:raise ValueError()
    n,f,d,w=map(int,m.groups())
    if not n or w>f+d or n*w<f+d:raise ValueError()
    return dict(schema="surface.summary.v1",samples=n,mean_fetch_us=round(f/n,2),
                mean_draw_us=round(d/n,2),max_cycle_us=w,
                dominant="fetch" if f>d else "draw" if d>f else "equal")

if __name__=="__main__":
    if sys.argv[1:]==["--test"]:
        record="surface_v1 samples=2 fetch_total_us=18 draw_total_us=19 max_cycle_us=24"
        result=parse(record)
        assert result["dominant"]=="draw" and result["mean_fetch_us"]==9
        for bad in [record+" extra",record.replace("=2 ","=0 "),record[:-2]+"8",record[:-2]+"42","",record+record]:
            try:parse(bad)
            except ValueError:continue
            raise AssertionError()
        print("PASS aggregate + 6 invalid records")
    else:
        try:
            print(json.dumps(parse(sys.stdin.read(256).rstrip("\r\n"))))
        except ValueError:
            print('{"status":"UNAVAILABLE"}')
            sys.exit(2)
