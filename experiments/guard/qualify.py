"""Reproduce a reviewed local binary without running the release executable."""
import hashlib,json,os,re,subprocess,sys
from pathlib import Path

def qualify(src,out,pin,package,minimum,required):
    src,out=Path(src).resolve(),Path(out).resolve()
    if out.exists() or src in out.parents or not re.fullmatch('[a-f0-9]{40}',pin):
        raise ValueError('fresh sibling and full pin required')
    env=dict(os.environ,CARGO_NET_OFFLINE='true',CARGO_TARGET_DIR=str(out/'target'),
             CARGO_TERM_COLOR='never',GIT_NO_REPLACE_OBJECTS='1',GIT_NO_LAZY_FETCH='1')
    if any(k in env for k in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_OBJECT_DIRECTORY')):
        raise ValueError('ambient Git override')
    def run(*cmd):
        return subprocess.check_output(cmd,cwd=root,env=env,text=True).strip()
    root=src
    if run('git','rev-parse',pin+'^{commit}')!=pin:raise ValueError('pin')
    root=out/'source'
    root.mkdir(parents=True)
    run('git','init','-q')
    run('git','fetch','--no-tags','--no-recurse-submodules',str(src),pin)
    run('git','checkout','--detach',pin)
    if run('git','rev-parse','HEAD')!=pin:raise ValueError('checkout')
    opts=['--locked','--offline','--release','-p',package,'--bin',package]
    run('cargo','build',*opts)
    binary=out/'target'/'release'/(package+('.exe' if os.name=='nt' else ''))
    digest=hashlib.sha256(binary.read_bytes()).hexdigest()
    previous=None
    for i in range(10):
        log=run('cargo','test',*opts,'--','--format','pretty','--test-threads',str(1 if i%2==0 else 4))
        names=sorted(re.findall(r'^test (\S+) \.\.\. ok$',log,re.M))
        if (len(names)<minimum or len(names)!=len(set(names)) or not set(required)<=set(names)
            or (previous is not None and names!=previous)
            or f'test result: ok. {len(names)} passed; 0 failed; 0 ignored;' not in log):
            raise ValueError('invalid test inventory')
        previous=names
    if run('git','status','--porcelain','--untracked-files=no') or hashlib.sha256(binary.read_bytes()).hexdigest()!=digest:
        raise ValueError('build drift')
    receipt=dict(stage='offline_only',commit=pin,tree=run('git','rev-parse','HEAD^{tree}'),
                 sha256=digest,tests=len(names),runs=10,cargo=run('cargo','--version'),rust=run('rustc','--version'))
    (out/'offline.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt))
if __name__=='__main__':qualify(*sys.argv[1:5],int(sys.argv[5]),sys.argv[6:])
