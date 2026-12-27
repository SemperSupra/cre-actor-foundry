"""Compose reviewed local commits in a fresh, disconnected clone. Never launch either binary."""
import hashlib,json,os,re,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(root,*args):
    return subprocess.run(args,cwd=root,check=True,stdout=subprocess.PIPE,text=True).stdout.strip()

def compose(src,dest,base,viewer,*reviewed,build=True):
    src,dest=Path(src).resolve(),Path(dest).resolve()
    pins=(base,*reviewed,viewer)
    if len(set(pins))!=len(pins):raise ValueError("duplicate revision")
    if any(not re.fullmatch('[a-f0-9]{40}',v) for v in pins):raise ValueError('full commit required')
    if dest.exists() or src in dest.parents:raise ValueError('new directory outside source required')
    for parent,child in zip(pins,pins[1:]):
        if run(src,'git','--no-replace-objects','show','-s','--format=%P',child)!=parent:
            raise ValueError('unexpected parent')

    dest.mkdir()
    run(dest,'git','init','-q')
    run(dest,'git','fetch','--no-tags','--no-recurse-submodules',str(src),viewer)
    run(dest,'git','checkout','--detach',viewer)
    if run(dest,'git','rev-parse','HEAD')!=viewer:raise ValueError('checkout')
    for parent,child in zip(pins,pins[1:]):
        if run(dest,'git','show','-s','--format=%P',child)!=parent:raise ValueError('checkout lineage')
    attach='crates/ironrdp-agent/src/attach.rs'
    if run(dest,'git','diff','--name-only',base,viewer,'--',attach):raise ValueError('overlapping patch')
    native=dest/'crates/ironrdp-native-attach'
    if not (native/'Cargo.toml').is_file():raise ValueError('viewer not present')
    run(dest,sys.executable,str(HERE/'apply.py'),str(dest))
    report=dict(chain=list(pins),tree=run(dest,'git','rev-parse','HEAD^{tree}'),base=base,viewer=viewer,stage='composed',binaries={})
    if build:
        env=dict(os.environ,CARGO_TARGET_DIR=str(dest/'target'),CARGO_NET_OFFLINE='true')
        for package in ('ironrdp-native-attach','ironrdp-agent'):
            for verb in ('test','build'):
                subprocess.run(['cargo',verb,'--locked','--offline','--release','-p',package],cwd=dest,env=env,check=True)
            binary=dest/'target'/'release'/(package+('.exe' if os.name=='nt' else ''))
            report['binaries'][package]=hashlib.sha256(binary.read_bytes()).hexdigest()
        report['stage']='built_not_launched'
    (dest/'composition.json').write_text(json.dumps(report,indent=2))
    return report
if __name__=='__main__':print(json.dumps(compose(*sys.argv[1:])))
