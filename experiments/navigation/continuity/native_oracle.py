"""Public-safe, standard-library structural oracles for synthetic native packages.

Not a full schema validator or native application round-trip test.
"""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import re, sys, json

V="http://schemas.microsoft.com/office/visio/2012/main"
P="http://schemas.microsoft.com/project"
def q(ns,tag): return f'{{{ns}}}{tag}'
def cells(el,ns=V):
    return {c.attrib['N']:c for c in el.findall(q(ns,'Cell'))}

def check_page(raw):
    root=ET.fromstring(raw); assert root.tag==q(V,'PageContents')
    shapes=root.findall(f'{q(V,"Shapes")}/{q(V,"Shape")}')
    byid={a.attrib['ID']:a for a in shapes}; assert len(byid)==len(shapes)
    expected={(a.attrib['ID'],side) for a in shapes if {'BeginX','EndX'}<=cells(a).keys() for side in ['BeginX','EndX']}
    found=set()
    for c in root.findall(f'{q(V,"Connects")}/{q(V,"Connect")}'):
        a=c.attrib; f,t=a['FromSheet'],a['ToSheet']; assert f in byid and t in byid
        side=a['FromCell']; assert side in ('BeginX','EndX')
        assert a['FromPart']==('9' if side=='BeginX' else '12')
        assert (f,side) not in found; found.add((f,side))
        m=re.fullmatch(r'Connections\.X([1-9]\d*)',a['ToCell']); assert m
        r=int(m[1]); assert int(a['ToPart'])==99+r
        rows=[x for s in byid[t].findall(q(V,'Section')) if s.get('N')=='Connection' for x in s.findall(q(V,'Row')) if int(x.attrib['IX'])==r-1]
        assert len(rows)==1 and {'X','Y'}<=cells(rows[0]).keys()
        for axis in ['X','Y']:
            form=cells(byid[f])[side[:-1]+axis].get('F','')
            assert f'Sheet.{t}!Connections.X{r}' in form and f'Sheet.{t}!Connections.Y{r}' in form
    assert expected==found, (expected-found,found-expected)
    return {'shapes':len(shapes),'connectors':len(expected)//2,'glue':len(found)}

def check_zip(path):
    with ZipFile(path) as z:
        assert z.testzip() is None
        pages=[k for k in z.namelist() if re.fullmatch(r'visio/pages/page\d+\.xml',k)]
        assert pages
        return {k:check_page(z.read(k)) for k in pages}

def project_constraints(raw):
    root=ET.fromstring(raw); assert root.tag==q(P,'Project')
    out={}
    for task in root.findall(f'{q(P,"Tasks")}/{q(P,"Task")}'):
        name=task.findtext(q(P,'Name')); code=task.findtext(q(P,'ConstraintType'))
        if code is not None:
            assert 0<=int(code)<=7
            date=task.findtext(q(P,'ConstraintDate'))
            if int(code)>=2: assert date and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}',date)
            assert name not in out
            out[name]=(code,date)
    return out

def self_test():
    ports='<Section N="Connection"><Row IX="0"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row></Section>'
    endpoints=''.join(f'<Cell N="{side}{axis}" V="0" F="PAR(PNT(Sheet.{n}!Connections.X1,Sheet.{n}!Connections.Y1))"/>' for side,n in [('Begin',1),('End',2)] for axis in ['X','Y'])
    connect='<Connect FromSheet="3" FromCell="BeginX" FromPart="9" ToSheet="1" ToCell="Connections.X1" ToPart="100"/><Connect FromSheet="3" FromCell="EndX" FromPart="12" ToSheet="2" ToCell="Connections.X1" ToPart="100"/>'
    page=f'<PageContents xmlns="{V}"><Shapes><Shape ID="1">{ports}</Shape><Shape ID="2">{ports}</Shape><Shape ID="3">{endpoints}</Shape></Shapes><Connects>{connect}</Connects></PageContents>'
    b=BytesIO()
    with ZipFile(b,'w') as z: z.writestr('visio/pages/page1.xml',page)
    assert check_zip(b)['visio/pages/page1.xml']=={'shapes':3,'connectors':1,'glue':2}
    for fault in [page.replace(connect,''),page.replace('ToSheet="1"','ToSheet="9"'),page.replace('ToPart="100"','ToPart="101"'),page.replace('Sheet.1!Connections.X1','Sheet.2!Connections.X1')]:
        try:check_page(fault)
        except AssertionError: pass
        else: raise AssertionError('mutated glue was incorrectly accepted')
    project=f'<Project xmlns="{P}"><Tasks><Task><Name>A</Name><ConstraintType>4</ConstraintType><ConstraintDate>2030-01-02T08:00:00</ConstraintDate></Task></Tasks></Project>'
    assert project_constraints(project)=={'A':('4','2030-01-02T08:00:00')}
    for bad in [project.replace('>4<','>8<'),project.replace('2030-01-02T08:00:00','')]:
        try:project_constraints(bad)
        except AssertionError: pass
        else: raise AssertionError('invalid project constraint accepted')
    print('PASS synthetic structural oracles: valid packages and six fault mutations.')
if __name__=='__main__':
    self_test()
    for p in sys.argv[1:]:
        print(json.dumps(check_zip(p) if p.endswith('.vsdx') else project_constraints(Path(p).read_bytes())))
