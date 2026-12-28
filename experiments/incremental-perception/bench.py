"""Synthetic line-oriented OCR benchmark, Linux, Pillow, Tesseract English."""
import hashlib, json, os, platform, resource, statistics, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, __version__ as pill
os.environ['OMP_THREAD_LIMIT']='1'
FONT=ImageFont.truetype('DejaVuSansMono.ttf',32)
WIDTH,HEIGHT,ROWS=960,48,12
def render(values):
    img=Image.new('L',(WIDTH,ROWS*HEIGHT),255)
    draw=ImageDraw.Draw(img)
    for i,line in enumerate(values):
        draw.text((40,i*HEIGHT+3),line,font=FONT,fill=0)
    return img
def ocr(im):
    header=f'P5\n{im.width} {im.height}\n255\n'.encode()
    out=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','6'],input=header+im.tobytes(),capture_output=True,check=True,timeout=10)
    return [' '.join(x.split()) for x in out.stdout.decode().splitlines() if x.strip()]
def corpus():
    values=[f'Item {i+1:02} amount {2200+17*i}' for i in range(ROWS)]
    yield list(values),None
    for step in range(1,25):
        if step in (4,8,12,16,20,24):dirty=[]
        elif step in (10,22):dirty=list(range(ROWS))
        elif step in (6,18):dirty=[1,9]
        else:dirty=[(step*7)%ROWS]
        for i in dirty:values[i]=f'Item {i+1:02} amount {3000+step*17+i}'
        yield list(values),dirty
from PIL import ImageChops
def cpu():
    t=os.times()
    return t.user+t.system+t.children_user+t.children_system
def box(i):return (0,i*HEIGHT,WIDTH,(i+1)*HEIGHT)
def run(mode):
    # Rendering is common input acquisition and excluded from both timed paths.
    data=[(v,d,render(v)) for v,d in corpus()]
    previous=None
    state=['']*ROWS
    calls=pixels=missed=changed=0
    faults=[]; repairs=[]; classes={}
    start=cpu(); tick=time.perf_counter()
    for step,(expected,d,im) in enumerate(data):
        t=time.perf_counter()
        group='full' if d is None or len(d)==ROWS else ('idle' if not d else 'sparse')
        if mode=='full' or previous is None:
            rows=list(range(ROWS))
        else:
            delta=ImageChops.difference(im,previous)
            rows=[i for i in range(ROWS) if delta.crop(box(i)).getbbox()]
            hints=[] if step==1 else d
            if rows!=hints:repairs.append(step)
        if rows:
            if len(rows)>ROWS//3:
                region=im
                rows=list(range(ROWS))
            else:
                region=Image.new('L',(WIDTH,HEIGHT*len(rows)),255)
                for k,i in enumerate(rows):region.paste(im.crop(box(i)),(0,HEIGHT*k))
            values=ocr(region)
            calls+=1
            pixels+=region.width*region.height
            if len(values)!=len(rows):raise ValueError((step,rows,values))
            for i,line in zip(rows,values):state[i]=line
        previous=im
        for i,(wanted,actual) in enumerate(zip(expected,state)):
            if wanted!=actual:faults.append([step,i,wanted,actual])
            if d and i in d:
                changed+=1
                missed+=wanted!=actual
        classes.setdefault(group,[]).append(time.perf_counter()-t)
    return dict(mode=mode,seconds=time.perf_counter()-tick,cpu_seconds=cpu()-start,
        frames=len(data),updates=changed,missed_updates=missed,wrong_rows=faults,
        hint_mismatch_frames=repairs,calls=calls,pixels=pixels,
        child_max_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        group_seconds={k:sum(v) for k,v in classes.items()})
if __name__=='__main__':
    if len(sys.argv)>1: print(json.dumps(run(sys.argv[1])))
    else:
        results=[]
        for mode in ('full','diff','diff','full'):
            r=json.loads(subprocess.check_output([sys.executable,__file__,mode]))
            results.append(r);print(r,flush=True,file=sys.stderr)
        summary={}
        for key in ('seconds','cpu_seconds','pixels','calls','child_max_rss_kib'):
            a,b=[statistics.mean(r[key] for r in results if r['mode']==m) for m in ['full','diff']]
            summary[key]=dict(full=a,diff=b,reduction=1-b/a)
        print(json.dumps(dict(system=platform.machine(),python=platform.python_version(),pillow=pill,
            font_hash=hashlib.sha256(Path(FONT.path).read_bytes()).hexdigest(),
            tesseract=subprocess.check_output(['tesseract','--version']).decode().splitlines()[0],
            results=results,summary=summary),indent=2))
        if any(r['wrong_rows'] or r['hint_mismatch_frames']!=([1] if r['mode']=='diff' else []) for r in results):sys.exit(1)
