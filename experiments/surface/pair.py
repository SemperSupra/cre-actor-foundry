"""Rebuild two reviewed local Git tips independently. Never launch either release."""
from pathlib import Path
import json,sys,hashlib,subprocess,os,re
from ancestry import inspect

def build(viewrepo,daemonrepo,out,base,view,daemon,expected_view,expected_daemon,*trees):
    dest=Path(out).resolve()
    sources=[Path(r).resolve() for r in (viewrepo,daemonrepo)]
    if dest.exists() or any(r in dest.parents for r in sources):raise ValueError('fresh sibling required')
    env=dict(os.environ,GIT_NO_REPLACE_OBJECTS='1',GIT_NO_LAZY_FETCH='1',CARGO_NET_OFFLINE='true')
    if any(k in env for k in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_OBJECT_DIRECTORY')):raise ValueError('ambient Git override')
    for s in (expected_view,expected_daemon):
        if not re.fullmatch('[a-fA-F0-9]{64}',s):raise ValueError('expected digest')
    if trees:
        if len(trees)!=2:raise ValueError('two trees required')
        for src,tip,want in zip(sources,[view,daemon],trees):
            if inspect(src,base,tip)['nodes'][tip]['tree']!=want:
                raise ValueError('review tree mismatch')
    dest.mkdir()
    report={}
    for src,tip,name,expected in zip(sources,[view,daemon],['ironrdp-native-attach','ironrdp-agent'],[expected_view,expected_daemon]):
        tree=inspect(src,base,tip)['nodes'][tip]['tree']
        root=dest/name
        root.mkdir()
        def git(*args):
            return subprocess.check_output(['git',*args],cwd=root,env=env,text=True).strip()
        git('init','-q')
        git('fetch','--no-tags','--no-recurse-submodules',str(src),tip)
        git('checkout','--detach',tip)
        if trees and tree!=trees[len(report)]:raise ValueError('review tree mismatch')
        if git('rev-parse','HEAD')!=tip or git('rev-parse','HEAD^{tree}')!=tree:raise ValueError('checkout')
        target=dest/(name+'-artifacts')
        for action in ('test','build'):
            subprocess.run(['cargo',action,'--release','--offline','--locked','-p',name],cwd=root,check=True,env=dict(env,CARGO_TARGET_DIR=str(target)))
        if git('status','--porcelain','--untracked-files=no'):raise ValueError('tracked changes')
        binary=target/'release'/(name+('.exe' if os.name=='nt' else ''))
        digest=hashlib.sha256(binary.read_bytes()).hexdigest()
        report[name]=dict(commit=tip,tree=tree,sha256=digest,match=digest==expected.lower())
    ok=all(row['match'] for row in report.values())
    report['stage']='hashes_match_only' if ok else 'review_required'
    (dest/'pair.json').write_text(json.dumps(report,indent=2))
    return ok
if __name__=='__main__':sys.exit(0 if build(*sys.argv[1:]) else 2)
