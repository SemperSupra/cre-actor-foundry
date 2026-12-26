"""Generate offline icon trials. The model gets only individual PNGs and PROMPT."""
import json, random, struct, sys, zlib
from pathlib import Path

PROMPT = ("Which of the four buttons has the only BLUE right-pointing play triangle? "
          "Reply 1, 2, 3 or 4 counting from left, or X for absent, multiple or obscured.")
def chunk(name, data):
    return struct.pack(">I", len(data))+name+data+struct.pack(">I", zlib.crc32(name+data))

def sample(i):
    rng = random.Random(953+i)
    slots = list('solp') # square, ring, left, play
    kind = i % 8
    if kind == 4:
        slots[-1] = 'g' # disabled
    elif kind == 5:
        slots[0] = 'p'
    elif kind == 6:
        slots[-1] = 'o'
    rng.shuffle(slots)
    unit = rng.choice([56,72,96])
    w,h = 4*unit,unit
    paper = 40 if i % 3 else 225
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            a,b = x%unit-unit//2, y-unit//2
            shape=slots[x//unit]
            u = -a if shape=='l' else a
            radius=unit//5
            area = a*a+b*b
            ink = {'s':max(abs(a),abs(b))<=radius,
                   'o':(radius-4)**2<=area<=radius**2}.get(shape,
                        -radius<=u<=radius and 2*abs(b)<=radius-u)
            rgb=(paper,)*3 if max(abs(a),abs(b))<unit//2-4 else (110,)*3
            if ink:
                rgb=(140,)*3 if shape=='g' else (20,120,245)
            if kind==7 and abs(b)<unit//4:
                rgb=(95,)*3
            raw.extend(c+rng.randint(-3,3) for c in rgb)
    data=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
    return data+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b''), str(slots.index('p')+1) if kind<4 else 'X'

def score(key, replies):
    if type(replies)!=dict or set(key)!=set(replies) or any(
        v not in ('1','2','3','4','X') for v in replies.values()):
        raise ValueError('Require exactly one string per image')
    wrong=sum(v!='X' and v!=key[k] for k,v in replies.items())
    missed=sum(v=='X' and v!=key[k] for k,v in replies.items())
    return dict(cases=len(key),wrong_proposals=wrong,missed=missed,passed=not (wrong or missed))

def unique(pairs):
    if len(dict(pairs))!=len(pairs):
        raise ValueError('duplicate key')
    return dict(pairs)

if __name__=='__main__':
    mode=sys.argv[1]
    cases={f'{i:02}.png':sample(i) for i in range(32)}
    key={k:v for k,(_,v) in cases.items()}
    if mode=='make':
        out=Path(sys.argv[2])
        out.mkdir()
        for k,(data,_) in cases.items():
            (out/k).write_bytes(data)
        print(PROMPT)
    elif mode=='score':
        report=score(key,json.loads(Path(sys.argv[2]).read_text(encoding='utf-8-sig'),object_pairs_hook=unique))
        print(json.dumps(report))
        sys.exit(int(not report['passed']))
    elif mode=='test':
        assert score(key,key)['passed']
        assert score(key,dict.fromkeys(key,'X'))['missed']==16
        assert score(key,dict.fromkeys(key,'1'))['wrong_proposals']>=16
        assert set(key.values())==set('1234X')
        for bad in [{},dict.fromkeys(key,1)]:
            try: score(key,bad)
            except ValueError: continue
            raise AssertionError('malformed accepted')
        print('PASS scorer only')
    else:
        sys.exit('make DIRECTORY | score JSON_FILE | test')
