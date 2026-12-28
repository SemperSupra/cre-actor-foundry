"""Generate only synthetic tables. Run once per writer, then once per reader."""
from pathlib import Path
from xml.etree import ElementTree as ET
from hashlib import sha256
import sys, subprocess, zipfile, json
from docx import Document

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def generate(p,n,tail):
    d=Document()
    d.add_paragraph('Boundary')
    t=d.add_table(rows=n,cols=2)
    for i,c in enumerate(t._cells):
        c.text='Cell%02d'%i
    if tail: d.add_paragraph('' if tail==1 else 'End')
    d.save('seed.docx')
    with zipfile.ZipFile('seed.docx') as src,zipfile.ZipFile(p,'w') as dst:
        for name in sorted(src.namelist()):
            dst.writestr(zipfile.ZipInfo(name),src.read(name))

def rows(p):
    if p.suffix=='.docx':
        with zipfile.ZipFile(p) as z: root=ET.fromstring(z.read('word/document.xml'))
        row,cell='tr','tc'
    else:
        root=ET.parse(p)
        row,cell='table-row','table-cell'
    return [[''.join(c.itertext()).strip() for c in r.findall('{*}'+cell)] for r in root.findall('.//{*}'+row)]

def convert(files,fmt,out):
    out.mkdir(parents=True,exist_ok=False)
    before=[digest(p) for p in files]
    subprocess.run(['soffice','-env:UserInstallation=file:///tmp/boundaryprofile','--headless','--convert-to',fmt,'--outdir',str(out),*map(str,files)],check=True,timeout=100,stdout=subprocess.DEVNULL)
    assert before==[digest(p) for p in files]
    result=[out/(p.stem+'.'+fmt.split(':')[0]) for p in files]
    assert all(p.stat().st_size>0 for p in result)
    return result

mode,build=sys.argv[1:]
print(subprocess.check_output(['soffice','--version'],text=True).strip(),flush=True)
base=Path('lab')
if mode=='write':
    src=base/build/'source'
    src.mkdir(parents=True)
    for n in (1,3):
        for tail in range(3): generate(src/f'r{n}t{tail}.docx',n,tail)
    files=sorted(src.glob('*.docx'))
    bins=convert(files,'doc:MS Word 97',src.parent/'binary')
    for p,b in zip(files,bins):
        print('HASH',build,p.stem,digest(p),digest(b))
elif mode=='read':
    for folder in sorted(base.iterdir()):
        files=sorted((folder/'source').glob('*.docx'))
        assert len(files)==6
        bins=[folder/'binary'/(p.stem+'.doc') for p in files]
        dest=folder/('by-'+build)
        stages=[convert(files,'fodt',dest/'baseline'),convert(bins,'fodt',dest/'intermediate'),convert(bins,'docx',dest/'return')]
        for p,*outputs in zip(files,*stages):
            expected=[['Cell%02d'%(2*r+c) for c in range(2)] for r in range(int(p.stem[1]))]
            assert rows(p)==expected
            actual=[rows(q) for q in outputs]
            doc=Document(outputs[-1])
            assert actual[-1]==[[c.text for c in r.cells] for t in doc.tables for r in t.rows]
            print('RESULT',folder.name,build,p.stem,['OK' if x==expected else x for x in actual],digest(outputs[-1]))
else: raise ValueError(mode)
