"""Generate offline English fixtures and verify Rust crops with Tesseract."""
import json,subprocess
from PIL import Image
from bench import render,corpus,ocr
data=list(corpus())
result=subprocess.run(['target/release/ocr_fixture'],input=b''.join(render(v).tobytes() for v,_ in data),capture_output=True,check=True)
observations={int(i):json.loads(rows) for i,rows in (line.split(' ',1) for line in result.stdout.decode().splitlines())}
expected={i:list(range(len(values))) if rows is None else sorted(rows)
          for i,(values,rows) in enumerate(data) if rows is None or rows}
assert observations==expected,(observations,expected)
assert len(result.stdout.splitlines())==len(expected)
print("SCOPE_SELECTION frames=25 selected=",sum(map(len,expected.values())))
state=['']*12
pixels=0
for i,(truth,_) in enumerate(data):
    if i in observations:
        with Image.open(f'crop-{i}.pgm') as im:
            pixels+=im.width*im.height
            lines=ocr(im)
        assert len(lines)==len(observations[i])
        for row,value in zip(observations[i],lines): state[row]=value
    assert state==truth,(i,state,truth)
print(f'OCR_INTEGRATION frames=25 rows=300 calls={len(observations)} pixels={pixels} errors=0')
