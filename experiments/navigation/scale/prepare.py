"""Generate factual fixtures from public NYC rows and local CPython stdlib."""
import ast,collections,datetime,hashlib,json,pathlib,sys,sysconfig
def dump(p,v):pathlib.Path(p).write_text(json.dumps(v,separators=(',',':'))+'\n')
def date(v):
 try:return datetime.datetime.strptime(v,'%m/%d/%Y').date().isoformat()
 except (TypeError,ValueError):return None
raw=pathlib.Path(sys.argv[1]).read_bytes();rows=json.loads(raw);out=[];groups={};skips=collections.Counter()
for row in rows:
 a=date(row.get('project_phase_actual_start_date'));actual=date(row.get('project_phase_actual_end_date'));b=actual or date(row.get('project_phase_planned_end_date'))
 if not a or not b:skips['missing usable dates']+=1;continue
 if b<a:skips['reversed']+=1;continue
 g=(row.get('project_building_identifier'),row.get('dsf_number_s_'))
 if g not in groups:groups[g]=len(groups)
 out.append([groups[g],row.get('project_geographic_district_','unknown'),row['project_phase_name'],a,b,'actual' if actual else 'forecast',row.get('project_status_name')])
dump('scale/project.json',out)
print('PROJECT',len(out),len(groups),dict(skips),min(r[3] for r in out),max(r[4] for r in out),hashlib.sha256(raw).hexdigest())
root=pathlib.Path(sysconfig.get_path('stdlib'));modules={}
for p in sorted(root.glob('*.py')):modules[p.stem]=p
for p in sorted(root.glob('*/__init__.py')):
 if p.parent.name not in ['site-packages','test','idlelib','tkinter','turtledemo','ensurepip']:modules[p.parent.name]=p
# Top-level public module graph from explicit import syntax (including conditional imports).
edges=set()
for k,p in modules.items():
 try:t=ast.parse(p.read_text(encoding='utf-8'))
 except (SyntaxError,UnicodeError):continue
 for m in ast.walk(t):
  targets=[a.name.split('.')[0] for a in m.names] if isinstance(m,ast.Import) else [m.module.split('.')[0]] if isinstance(m,ast.ImportFrom) and m.module and m.level==0 else []
  for v in targets:
   if v in modules and v!=k:edges.add((k,v))
dump('scale/figure.json',{'nodes':sorted(modules),'edges':sorted(edges)})
print('FIGURE',len(modules),len(edges),sys.version.split()[0])
