#!/usr/bin/env python3
"""Synthetic staged legacy office conversion oracle, no private data.

Only synthetic fixtures authored here may be converted. The independent ZIP/XML
and flat ODF readers observe a bounded contract, not full file-format fidelity.
The legacy binary is decoded by the selected LibreOffice build; therefore a
first discrepancy at legacy-flat cannot distinguish writer vs binary reader.
A detected loss is a HOLD, never promoted. Exit 0 means the experiments and
negative-control oracle ran, not that every format qualified.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET
import zipfile

N = {
    'office':'urn:oasis:names:tc:opendocument:xmlns:office:1.0',
    'text':'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
    'table':'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
    'style':'urn:oasis:names:tc:opendocument:xmlns:style:1.0',
    'draw':'urn:oasis:names:tc:opendocument:xmlns:drawing:1.0',
    'presentation':'urn:oasis:names:tc:opendocument:xmlns:presentation:1.0',
    'svg':'urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0',
    'fo':'urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0',
    'of':'urn:oasis:names:tc:opendocument:xmlns:of:1.2',
    'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    's':'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'p':'http://schemas.openxmlformats.org/presentationml/2006/main',
    'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'pr':'http://schemas.openxmlformats.org/package/2006/relationships',
}
ODFNS = ' '.join('xmlns:%s="%s"'%(k,v) for k,v in N.items() if not k in {'w','s','p','a','r','pr'})
PREFIX = 'Uplift witness – Straße / ภาษาไทย'
CELLS = [['Alpha', 'Beta'], ['Gamma', 'Delta']]
SLIDE = 'Slide witness 731'
NOTE = 'Notes witness 947'
HIDDEN = 'Hidden witness 283'

def tag(p): 
    k,x=p.split(':')
    return '{'+N[k]+'}'+x

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def normtext(e, name):
    return ''.join(t.text or '' for t in e.findall('.//'+tag(name)))

def odf(kind, body, styles=''):
    return f'<?xml version="1.0" encoding="UTF-8"?><office:document {ODFNS} office:mimetype="application/vnd.oasis.opendocument.{kind}" office:version="1.2"><office:styles/><office:automatic-styles>{styles}</office:automatic-styles><office:body><office:{kind}>{body}</office:{kind}></office:body></office:document>'

def word(trailing):
    rows=''.join('<table:table-row>'+''.join(f'<table:table-cell office:value-type="string"><text:p>{x}</text:p></table:table-cell>' for x in row)+'</table:table-row>' for row in CELLS)
    return odf('text',f'<text:p>{PREFIX}</text:p><table:table table:name="WitnessTable"><table:table-column table:number-columns-repeated="2"/>{rows}</table:table>'+('<text:p/>' if trailing else ''))

def sheet():
    def v(x): return f'<table:table-cell office:value-type="float" office:value="{x}"><text:p>{x}</text:p></table:table-cell>'
    def row(x): return '<table:table-row>'+x+'</table:table-row>'
    data=row(v(3))+row(v(4))+row('<table:table-cell table:formula="of:=SUM([.A1:.A2])" office:value-type="float" office:value="7"><text:p>7</text:p></table:table-cell>')
    hidden=row(f'<table:table-cell office:value-type="string"><text:p>{HIDDEN}</text:p></table:table-cell>')
    styles='<style:style style:name="HiddenTable" style:family="table"><style:table-properties table:display="false"/></style:style>'
    return odf('spreadsheet',f'<table:table table:name="Values">{data}</table:table><table:table table:name="Hidden" table:style-name="HiddenTable">{hidden}</table:table>',styles)

def slides():
    def frame(s,y,cls):
        return f'<draw:frame presentation:class="{cls}" svg:x="1cm" svg:y="{y}cm" svg:width="18cm" svg:height="3cm"><draw:text-box><text:p>{s}</text:p></draw:text-box></draw:frame>'
    return odf('presentation', f'<draw:page draw:name="Slide 1">{frame(SLIDE,2,"title")}<presentation:notes>{frame(NOTE,12,"notes")}</presentation:notes></draw:page>')

@dataclass(frozen=True)
class Case:
    name:str
    kind:str
    fixture:str
    flat:str
    modern:str
    legacy:str
    modern_filter:str
    legacy_filter:str
    expected:dict

def cases():
    w={'prefix':True,'tables':CELLS}
    s={'sheets':['Values','Hidden'],'hidden':True,'a1':'3','a2':'4','formula':'SUM(A1:A2)','cache':'7','hidden_value':HIDDEN}
    p={'slides':1,'slide_marker':True,'notes_marker':True}
    return [
        Case('doc_terminal_table','word',word(False),'fodt','docx','doc','Office Open XML Text','MS Word 97',w),
        Case('doc_trailing_empty_paragraph','word',word(True),'fodt','docx','doc','Office Open XML Text','MS Word 97',w),
        Case('xls_values_formula_hidden','sheet',sheet(),'fods','xlsx','xls','Calc MS Excel 2007 XML','MS Excel 97',s),
        Case('ppt_slide_and_notes','slides',slides(),'fodp','pptx','ppt','Impress MS PowerPoint 2007 XML','MS PowerPoint 97',p),
    ]

def xml(z,name): return ET.fromstring(z.read(name))

def number(v):
    if v is None or v=='': return None
    try:
        f=float(v)
        return str(int(f)) if f.is_integer() else str(f)
    except ValueError: return v

def formula(v):
    if not v: return None
    return v.upper().replace('OF:=','').lstrip('=').replace('[.','').replace(':.',':').replace(']','').replace('$','')

def read_word_zip(z):
    r=xml(z,'word/document.xml')
    tables=r.findall('.//w:tbl',N)
    rows=[]
    for table in tables:
        rows.extend([[normtext(c,'w:t') for c in row.findall('w:tc',N)] for row in table.findall('w:tr',N)])
    return {'prefix':PREFIX in normtext(r,'w:t'),'tables':rows}

def read_word_flat(r):
    rows=[]
    for table in r.findall('.//office:text//table:table',N):
        rows.extend([[''.join(c.itertext()).strip() for c in row.findall('table:table-cell',N)] for row in table.findall('table:table-row',N)])
    return {'prefix':PREFIX in ''.join(r.itertext()),'tables':rows}

def rel_targets(z, base, rels):
    import posixpath
    return {i.attrib['Id']: (i.attrib['Target'].lstrip('/') if i.attrib['Target'].startswith('/') else posixpath.normpath(posixpath.join(base,i.attrib['Target']))) for i in xml(z,rels).findall('pr:Relationship',N) if i.attrib.get('TargetMode')!='External'}

def read_sheet_zip(z):
    book=xml(z,'xl/workbook.xml')
    sheets=book.findall('s:sheets/s:sheet',N)
    targets=rel_targets(z,'xl','xl/_rels/workbook.xml.rels')
    strings=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        strings=[normtext(i,'s:t') for i in xml(z,'xl/sharedStrings.xml').findall('s:si',N)]
    def cell(sheet,ref):
        sh=next((x for x in sheets if x.attrib['name']==sheet),None)
        if sh is None: return (None,None)
        root=xml(z,targets[sh.attrib[tag('r:id')]])
        c=next((x for x in root.findall('.//s:c',N) if x.attrib.get('r')==ref),None)
        if c is None: return (None,None)
        v=c.findtext('s:v',None,N)
        f=c.findtext('s:f',None,N)
        if c.attrib.get('t')=='s' and v is not None: v=strings[int(v)]
        elif c.attrib.get('t')=='inlineStr': v=normtext(c,'s:t')
        return v,f
    val,fx=cell('Values','A3')
    hidden=next((x for x in sheets if x.attrib['name']=='Hidden'),None)
    return {'sheets':[x.attrib['name'] for x in sheets],'hidden':hidden is not None and hidden.attrib.get('state') in ('hidden','veryHidden'),'a1':number(cell('Values','A1')[0]),'a2':number(cell('Values','A2')[0]),'formula':formula(fx),'cache':number(val),'hidden_value':cell('Hidden','A1')[0]}

def read_sheet_flat(r):
    tabs=r.findall('.//office:spreadsheet/table:table',N)
    names=[x.attrib[tag('table:name')] for x in tabs]
    def val(name,idx):
        t=next((x for x in tabs if x.attrib.get(tag('table:name'))==name),None)
        if t is None: return (None,None)
        for row in t.findall('table:table-row',N):
            n=int(row.attrib.get(tag('table:number-rows-repeated'),'1'))
            if idx<n:
                c=row.find('table:table-cell',N)
                if c is None: return None,None
                value=c.attrib.get(tag('office:value'))
                if value is None: value=''.join(c.itertext()).strip() or None
                return value,c.attrib.get(tag('table:formula'))
            idx-=n
        return None,None
    tab=next((x for x in tabs if x.attrib.get(tag('table:name'))=='Hidden'),None)
    style=None if tab is None else tab.attrib.get(tag('table:style-name'))
    hidden=False
    for x in r.findall('.//style:style',N):
        if x.attrib.get(tag('style:name'))==style and x.attrib.get(tag('style:family'))=='table':
            props=x.find('style:table-properties',N)
            hidden=props is not None and props.attrib.get(tag('table:display'))=='false'
    v,fx=val('Values',2)
    return {'sheets':names,'hidden':hidden,'a1':number(val('Values',0)[0]),'a2':number(val('Values',1)[0]),'formula':formula(fx),'cache':number(v),'hidden_value':val('Hidden',0)[0]}

def read_slides_zip(z):
    import re
    names=[n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide[0-9]+\.xml',n)]
    # Count notes only when referenced by the related slide, rather than
    # accepting orphan notes content merely present somewhere in the package.
    notes=[]
    for name in names:
        relname='ppt/slides/_rels/'+name.split('/')[-1]+'.rels'
        if relname not in z.namelist(): continue
        targets=rel_targets(z,'ppt/slides',relname)
        for rel in xml(z,relname).findall('pr:Relationship',N):
            if rel.attrib.get('Type','').endswith('/notesSlide') and rel.attrib.get('Id') in targets:
                target=targets[rel.attrib['Id']]
                if target in z.namelist(): notes.append(target)
    return {'slides':len(names),'slide_marker':any(SLIDE in normtext(xml(z,n),'a:t') for n in names),'notes_marker':any(NOTE in normtext(xml(z,n),'a:t') for n in notes)}

def read_slides_flat(r):
    pages=r.findall('.//office:presentation/draw:page',N)
    notes=[e for p in pages for e in p.findall('presentation:notes',N)]
    return {'slides':len(pages),'slide_marker':any(SLIDE in ''.join(x.itertext()) for p in pages for x in p if x.tag!=tag('presentation:notes')),'notes_marker':any(NOTE in ''.join(e.itertext()) for e in notes)}

def witness(path, kind, flat):
    if flat:
        r=ET.parse(path).getroot()
        return {'word':read_word_flat,'sheet':read_sheet_flat,'slides':read_slides_flat}[kind](r)
    with zipfile.ZipFile(path) as z:
        return {'word':read_word_zip,'sheet':read_sheet_zip,'slides':read_slides_zip}[kind](z)

def classify(expected, baseline, baseline_flat, legacy_flat, uplift, uplift_flat):
    # First observed structural difference, not unwarranted attribution.
    if baseline!=expected: return 'HOLD_BASELINE_GENERATION'
    if baseline_flat!=expected: return 'HOLD_BASELINE_READER'
    if legacy_flat!=expected: return 'HOLD_LEGACY_WRITE_OR_READ'
    if uplift!=expected: return 'HOLD_UPLIFT_EMIT'
    if uplift_flat!=expected: return 'HOLD_UPLIFT_READER'
    return 'PASS_SCOPED'

def negative_controls():
    expected={'table':[['a','b']]}
    bad={'table':[]}
    assert classify(expected,*[expected]*5)=='PASS_SCOPED'
    for i,reason in enumerate(('HOLD_BASELINE_GENERATION','HOLD_BASELINE_READER','HOLD_LEGACY_WRITE_OR_READ','HOLD_UPLIFT_EMIT','HOLD_UPLIFT_READER')):
        stages=[expected]*5;stages[i]=bad
        assert classify(expected,*stages)==reason
    assert classify(expected,expected,expected,bad,expected,expected)=='HOLD_LEGACY_WRITE_OR_READ'

def convert(exe, work, stage, src, ext, filter_name=None):
    target=work/stage
    target.mkdir()
    profile=(work/('profile_'+stage)).resolve().as_uri()
    spec=ext+((':'+filter_name) if filter_name else '')
    old=sha(src)
    cmd=[exe,'-env:UserInstallation='+profile,'--headless','--nologo','--nodefault','--norestore','--convert-to',spec,'--outdir',str(target),str(src)]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=90,check=False)
    out=target/(src.stem+'.'+ext)
    if sha(src)!=old: raise RuntimeError('source modified by conversion')
    if p.returncode!=0 or not out.is_file() or out.stat().st_size==0:
        raise RuntimeError('conversion failure: '+str(p.returncode)+' '+p.stdout.strip()+' '+p.stderr.strip())
    if ext in ('doc','xls','ppt') and out.read_bytes()[:8]!=bytes.fromhex('d0cf11e0a1b11ae1'):
        raise RuntimeError('legacy output is not an OLE compound file')
    shutil.rmtree(work/('profile_'+stage))
    return out, {'source':str(src.relative_to(work)),'source_sha256':old,'result':str(out.relative_to(work)),'result_sha256':sha(out),'log':(p.stdout+p.stderr).strip()}

def run_case(exe, root, case):
    work=root/case.name;work.mkdir()
    source=work/('source.'+case.flat);source.write_text(case.fixture,encoding='utf-8')
    ledger=[];obs={};srcs={}
    def c(stage,src,ext,filter_name=None):
        out, receipt=convert(exe,work,stage,src,ext,filter_name)
        ledger.append(receipt);srcs[out]=receipt['result_sha256'];return out
    srcs[source]=sha(source)
    try:
        b=c('baseline',source,case.modern,case.modern_filter)
        obs['baseline']=witness(b,case.kind,False)
        bf=c('baseline_flat',b,case.flat)
        obs['baseline_flat']=witness(bf,case.kind,True)
        l=c('legacy',b,case.legacy,case.legacy_filter)
        lf=c('legacy_flat',l,case.flat)
        obs['legacy_flat']=witness(lf,case.kind,True)
        u=c('uplift',l,case.modern,case.modern_filter)
        obs['uplift']=witness(u,case.kind,False)
        uf=c('uplift_flat',u,case.flat)
        obs['uplift_flat']=witness(uf,case.kind,True)
        status=classify(case.expected,*(obs[k] for k in ('baseline','baseline_flat','legacy_flat','uplift','uplift_flat')))
    except (RuntimeError,subprocess.TimeoutExpired,OSError,ET.ParseError,KeyError,ValueError,zipfile.BadZipFile) as e:
        status='HOLD_EXPERIMENT_ERROR';obs['error']=str(e)
    unchanged=all(p.is_file() and sha(p)==h for p,h in srcs.items())
    if not unchanged: status='HOLD_CUSTODY'
    deltas={stage:{k:{'expected':v,'observed':value.get(k)} for k,v in case.expected.items() if value.get(k)!=v} for stage,value in obs.items() if isinstance(value,dict)}
    return {'case':case.name,'status':status,'expected':case.expected,'observations':obs,'deltas':deltas,'all_stage_artifacts_unchanged':unchanged,'receipts':ledger}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True,help='new output directory, never overwritten')
    parser.add_argument('--soffice',default=shutil.which('soffice') or shutil.which('libreoffice'))
    args=parser.parse_args()
    if not args.soffice: parser.error('LibreOffice executable unavailable')
    negative_controls()
    args.out.mkdir(parents=True,exist_ok=False)
    version=subprocess.run([args.soffice,'--version'],capture_output=True,text=True,timeout=30,check=True).stdout.strip()
    results=[]
    for case in cases():
        result=run_case(args.soffice,args.out,case)
        results.append(result)
        print(json.dumps({k:result[k] for k in ('case','status','all_stage_artifacts_unchanged','deltas')},ensure_ascii=False),flush=True)
    (args.out/'report.json').write_text(json.dumps({'version':version,'scope':'synthetic bounded semantic witnesses, not full native fidelity','negative_controls':7,'results':results},indent=2,ensure_ascii=False),encoding='utf-8')
    print(version,flush=True)
    if any(x['status'] in {'HOLD_EXPERIMENT_ERROR','HOLD_CUSTODY','HOLD_BASELINE_GENERATION','HOLD_BASELINE_READER'} for x in results):
        raise SystemExit(1)
if __name__=='__main__': main()
