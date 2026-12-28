"""Conservative, read-only neutral witnesses for a bounded VSDX/MSPDI subset.

Not a full parser, schema certification, native Office test or binary uplift engine.
Exact UID / page-local shape IDs are identity within one revision; remapping must
be proven separately. Unexplained loss and ambiguous identities HOLD, not guessed.
"""
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from datetime import datetime
import hashlib, json, posixpath, re
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile
V='http://schemas.microsoft.com/office/visio/2012/main'
P='http://schemas.microsoft.com/project'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PR='http://schemas.openxmlformats.org/package/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'
MAX_PART=64*1024*1024
MAX_TOTAL=128*1024*1024
MAX_ENTRIES=8192
def q(ns,t):return '{%s}%s'%(ns,t)
def digest(b):return hashlib.sha256(b).hexdigest()
def fail(pred,msg):
    if not pred: raise ValueError(msg)
def xml(raw):
    fail(len(raw)<=MAX_PART,'part too large')
    # Only inspect standard UTF-8/UTF-16 XML; DTD/entity expansion outside scope.
    scan=raw.replace(b'\x00',b'').upper()
    fail(b'<!DOCTYPE' not in scan and b'<!ENTITY' not in scan,'DTD/entities out of scope')
    return ET.fromstring(raw)
def unique(seq,key,what):
    out={}
    for x in seq:
        v=key(x)
        fail(v is not None and v!='' and v not in out,'missing/duplicate '+what)
        out[v]=x
    return out
def local(tag):return tag.rsplit('}',1)[-1]
def canon(e):
    # Preserve mixed text and meaningful child order. Strip indentation only
    # for parents having children outside rich text; conservative lexical match.
    children=list(e)
    t=e.text or ''
    if children and not t.strip() and local(e.tag)!='Text':t=''
    return [e.tag,sorted(e.attrib.items()),t,[[canon(c),c.tail if c.tail and (c.tail.strip() or local(e.tag)=='Text') else ''] for c in children]]
def record(e):return digest(json.dumps(canon(e),ensure_ascii=False,separators=(',',':')).encode())
def num(v,label):
    try:
        n=Decimal(v);fail(n.is_finite(),'non-finite '+label);return n
    except (InvalidOperation,TypeError):raise ValueError('invalid numeric '+label)
def integer(v,label):
    n=num(v,label);fail(n==n.to_integral_value(),'invalid integer '+label);return int(n)
def date(v,label):
    try:return datetime.fromisoformat(v)
    except (ValueError,TypeError):raise ValueError('invalid date '+label)
@dataclass
class Witness:
    kind:str
    records:dict=field(default_factory=dict)
    counts:dict=field(default_factory=dict)
    caveats:list=field(default_factory=list)
    def put(self,key,value):
        fail(key not in self.records,'ambiguous record '+repr(key));self.records[key]=value
    def fingerprint(self):
        return digest(json.dumps(sorted((list(k),v) for k,v in self.records.items()),ensure_ascii=False,separators=(',',':')).encode())
def project(path):
    path=Path(path);fail(path.stat().st_size<=MAX_PART,'MSPDI exceeds bounded reader')
    root=xml(path.read_bytes());fail(root.tag==q(P,'Project'),'not MSPDI XML')
    w=Witness('MSPDI');tasks=unique(root.findall(f'{q(P,"Tasks")}/{q(P,"Task")}'),lambda t:t.findtext(q(P,'UID')),'task UID')
    fail(bool(tasks),'no task records')
    task_count=0; links=0
    for uid,t in tasks.items():
        integer(uid,'UID')
        task_count+=uid!='0'; scalar=[e for e in t if local(e.tag) not in ('PredecessorLink','Baseline')]
        unique(scalar,lambda e:e.tag,'task field') # explicit fail-closed for unsupported repeats
        for e in scalar:
            w.put(('task',uid,local(e.tag)),record(e))
        dates={tag:t.findtext(q(P,tag)) for tag in ('Start','Finish','ConstraintDate')}
        for tag,v in dates.items():
            if v is not None:date(v,tag)
        if dates['Start'] is not None and dates['Finish'] is not None:
            fail(date(dates['Start'],'Start')<=date(dates['Finish'],'Finish'),'finish before start')
        code=t.findtext(q(P,'ConstraintType'))
        if code is not None:
            c=integer(code,'constraint type');fail(0<=c<=7,'constraint enum not supported')
            fail(c<2 or dates['ConstraintDate'] is not None,'dated constraint missing date')
        pc=t.findtext(q(P,'PercentComplete'))
        if pc is not None:fail(0<=num(pc,'percent complete')<=100,'percent out of range')
        baselines=unique(t.findall(q(P,'Baseline')),lambda b:b.findtext(q(P,'Number')),'baseline number')
        for n,b in baselines.items():w.put(('baseline',uid,n),record(b))
        for link in t.findall(q(P,'PredecessorLink')):
            pred=link.findtext(q(P,'PredecessorUID')); typ=link.findtext(q(P,'Type')); cross=link.findtext(q(P,'CrossProject')) or '0'
            fail(pred in tasks or cross=='1','dangling predecessor UID')
            fail(pred!=uid or cross=='1','self dependency')
            fail(typ in ('0','1','2','3'),'unknown dependency type')
            fail(cross in ('0','1'),'invalid cross-project flag')
            if link.findtext(q(P,'LinkLag')) is not None:integer(link.findtext(q(P,'LinkLag')),'lag')
            # CrossProject absent vs false is documented normalization; no
            # date/time/lag unit/format, baseline or resource values normalized.
            children=unique(list(link),lambda x:x.tag,'link field')
            w.put(('link',uid,pred,typ,cross),{local(k):record(e) for k,e in children.items() if k!=q(P,'CrossProject')})
            links+=1
    # Coverage of other project parts (resources/calendars/assignments included)
    # is exact structural hash, not semantic interpretation; deletion visible.
    unique([e for e in root if e.tag!=q(P,'Tasks')],lambda e:e.tag,'project root field')
    for e in root:
        if e.tag!=q(P,'Tasks'):w.put(('project',local(e.tag)),record(e))
    w.counts={'tasks':task_count,'summary':int('0' in tasks),'links':links,'baselines':sum(k[0]=='baseline' for k in w.records),'resources':len(root.findall(f'{q(P,"Resources")}/{q(P,"Resource")}')),'assignments':len(root.findall(f'{q(P,"Assignments")}/{q(P,"Assignment")}'))}
    w.caveats=['MSPDI read-only package witness only; native scheduling, calendar arithmetic, resource units, optimizer correctness and legacy MPP not qualified. UID remap not inferred.']
    return w

def cells(e):
    return unique(e.findall(q(V,'Cell')),lambda c:c.get('N'),'ShapeSheet cell')
def normalized_target(source,target):
    fail(target and not any(x in target for x in ('\\','?', '#', ':')),'unsupported relationship target')
    target=unquote(target);fail(not any(x in target for x in ('\\','?', '#', ':')),'unsupported decoded target')
    out=posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join(posixpath.dirname(source),target))
    fail(out!='..' and not out.startswith('../') and out!='.','relationship outside package')
    return out
def source_for_rels(name):
    if name=='_rels/.rels':return ''
    directory,file=posixpath.split(name); parent,leaf=posixpath.split(directory)
    fail(leaf=='_rels' and file.endswith('.rels'),'bad relationship part name')
    return posixpath.join(parent,file[:-5])
def visio(path):
    w=Witness('VSDX')
    with ZipFile(path) as z:
        info=z.infolist()
        fail(len(info)<=MAX_ENTRIES and sum(i.file_size for i in info)<=MAX_TOTAL,'package exceeds bounded reader')
        names={i.filename for i in info};fail(len(names)==len(info),'duplicate package entry')
        for i in info:
            fail(i.file_size<=MAX_PART and not i.filename.startswith('/') and '\\' not in i.filename and '..' not in i.filename.split('/'),'unsafe/oversized part')
        fail({'[Content_Types].xml','visio/pages/pages.xml','visio/pages/_rels/pages.xml.rels'}<=names,'required parts missing')
        relparts={}
        for n in sorted(names):
            if not n.endswith('.rels'):continue
            src=source_for_rels(n);fail(not src or src in names,'orphan relationship part')
            rr=xml(z.read(n));fail(rr.tag==q(PR,'Relationships'),'wrong relationship namespace')
            relparts[src]=unique(rr.findall(q(PR,'Relationship')),lambda e:e.get('Id'),'relationship id')
            for rid,e in relparts[src].items():
                a=e.attrib
                if a.get('TargetMode')!='External':
                    dest=normalized_target(src,a.get('Target',''));fail(dest in names,'dangling relationship')
                else:
                    w.caveats.append('External relationship recorded, not resolved.')
                w.put(('relationship',src,rid),dict(sorted(a.items())))
        types=xml(z.read('[Content_Types].xml'));fail(types.tag==q(CT,'Types'),'bad content types')
        w.put(('part','[Content_Types].xml'),record(types))
        ppath='visio/pages/pages.xml';pages=xml(z.read(ppath));fail(pages.tag==q(V,'Pages'),'bad pages root')
        bypage=unique(pages.findall(q(V,'Page')),lambda e:e.get('ID'),'page ID');fail(bypage,'no pages')
        used=set(); shape_count=connector_count=glue_count=0; grouped=0
        for pid,page in bypage.items():
            w.put(('page',pid),record(page))
            rel=page.find(q(V,'Rel'));fail(rel is not None,'missing page relationship')
            rid=rel.get(q(R,'id'));pr=relparts.get(ppath,{}).get(rid);fail(pr is not None and pr.get('Type','').endswith('/page') and pr.get('TargetMode')!='External','invalid page relationship')
            target=normalized_target(ppath,pr.get('Target'));fail(target not in used,'duplicate page part');used.add(target)
            r=xml(z.read(target));fail(r.tag==q(V,'PageContents'),'wrong page contents')
            shp={}
            def walk(parent,parent_id=None):
                nonlocal grouped
                for s in parent.findall(f'{q(V,"Shapes")}/{q(V,"Shape")}'):
                    sid=s.get('ID');fail(sid is not None and sid not in shp,'ambiguous page-local shape ID')
                    shp[sid]=(s,parent_id);grouped+=int(parent_id is not None)
                    walk(s,sid)
            walk(r)
            cs={sid:cells(s) for sid,(s,_) in shp.items()}
            expected=set()
            for sid,(s,parent) in shp.items():
                c=cs[sid];shape_count+=1
                endpoints={'BeginX','BeginY','EndX','EndY'}
                if endpoints&set(c):
                    fail(endpoints<=set(c),'partial 1D endpoint set')
                    for e in endpoints:num(c[e].get('V'),'endpoint')
                    expected.update((sid,side) for side in ('BeginX','EndX'));connector_count+=1
                # Exclude nested Shapes from parent record, record containment separately.
                w.put(('shape',pid,sid),{'parent':parent,'attrs':dict(sorted(s.attrib.items())),'content':[record(e) for e in s if e.tag!=q(V,'Shapes')]})
            # Preserve unknown page children as structural witnesses.
            for j,e in enumerate(r):
                if e.tag not in (q(V,'Shapes'),q(V,'Connects')):w.put(('page-element',pid,str(j)),record(e))
            found=set()
            for e in r.findall(f'{q(V,"Connects")}/{q(V,"Connect")}'):
                a=e.attrib;from_id=a.get('FromSheet');to_id=a.get('ToSheet');side=a.get('FromCell')
                fail(from_id in shp and to_id in shp and (from_id,side) in expected,'unresolved or unsupported glue endpoint')
                k=(from_id,side);fail(k not in found,'duplicate endpoint');found.add(k)
                fail(a.get('FromPart')==('9' if side=='BeginX' else '12'),'wrong FromPart')
                m=re.fullmatch(r'Connections\.X([1-9]\d*)',a.get('ToCell',''));fail(m is not None,'unsupported glue port')
                ix=int(m[1]);fail(a.get('ToPart')==str(99+ix),'wrong ToPart')
                t=shp[to_id][0]
                rows=[row for sec in t.findall(q(V,'Section')) if sec.get('N')=='Connection' for row in sec.findall(q(V,'Row')) if row.get('IX')==str(ix-1)]
                fail(len(rows)==1 and {'X','Y'}<=set(cells(rows[0])),'missing/ambiguous target port')
                for axis in ('X','Y'):
                    f=cs[from_id][side[:-1]+axis].get('F','')
                    # Strictly recognize adapter emitted expression; unlike substring
                    # matching this rejects valid-looking reference followed by +1.
                    fail(re.fullmatch(r'PAR\(PNT\(Sheet\.'+re.escape(to_id)+r'!Connections\.X'+str(ix)+r',Sheet\.'+re.escape(to_id)+r'!Connections\.Y'+str(ix)+r'\)\)',f) is not None,'unsupported or inconsistent endpoint formula')
                w.put(('glue',pid,from_id,side),dict(sorted(a.items())));glue_count+=1
            fail(found==expected,'unglued endpoint in bounded adapter dialect')
        # Preserve masters, themes, images, embeds, unknown data verbatim by hash.
        modeled=used|{'[Content_Types].xml',ppath}|{n for n in names if n.endswith('.rels')}
        for n in sorted(names-modeled):w.put(('part',n),digest(z.read(n)))
        w.counts={'pages':len(bypage),'shapes':shape_count,'connectors':connector_count,'glue':glue_count,'group_children':grouped,'unmodeled_parts':len(names-modeled)}
        w.caveats=list(sorted(set(w.caveats)))+['VSDX bounded fully glued endpoint dialect, page-local IDs; native group behavior, master resolution, relabel/re-ID, visual fidelity and legacy VSD not qualified. Unknown parts tracked by exact byte hash.']
    return w
def compare(a,b,allow_added=None):
    """Classify source-relative changes. Optional explicitly approved additions.
    Never silently approve a new default or removed source record."""
    fail(a.kind==b.kind,'different candidate kinds')
    missing=sorted(a.records.keys()-b.records.keys())
    added=sorted(b.records.keys()-a.records.keys())
    changed=sorted(k for k in a.records.keys()&b.records.keys() if a.records[k]!=b.records[k])
    allowed=[k for k in added if allow_added and allow_added(k)]
    unexplained=[k for k in added if k not in allowed]
    return {'status':'PASS_BOUNDED' if not (missing or changed or unexplained) else 'HOLD',
            'removed':len(missing),'changed':len(changed),'added':len(added),'added_unexplained':len(unexplained),
            'removed_sample':[list(k) for k in missing[:12]],'changed_sample':[list(k) for k in changed[:12]],'added_sample':[list(k) for k in unexplained[:12]]}
def read(p):
    p=Path(p)
    return visio(p) if p.suffix.lower()=='.vsdx' else project(p)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('paths',nargs='+');parser.add_argument('--compare',action='store_true');args=parser.parse_args()
    ws=[]
    for p in args.paths:
        w=read(p);ws.append(w)
        print(json.dumps({'file':Path(p).name,'kind':w.kind,'counts':w.counts,'fingerprint':w.fingerprint(),'caveats':w.caveats}))
    if args.compare:
        fail(len(ws)==2,'compare requires two paths');print(json.dumps(compare(*ws)))
