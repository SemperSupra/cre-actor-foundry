"""Read-only local inventory. Emit only commit IDs, tree IDs and parents."""
import json,os,re,subprocess,sys

def inspect(repo,base,*tips):
    if not tips or len(set((base,*tips)))!=1+len(tips):
        raise ValueError('distinct pins needed')
    def valid(s):
        if not re.fullmatch('[a-f0-9]{40}',s):raise ValueError('full SHA required')
        return s
    def read(sha):
        data=subprocess.check_output(['git','--no-replace-objects','cat-file','commit',valid(sha)],
            cwd=repo,env=dict(os.environ,GIT_NO_LAZY_FETCH='1',GIT_TERMINAL_PROMPT='0'),
            stderr=subprocess.DEVNULL).split(b'\n\n',1)[0].splitlines()
        tree,=[valid(s[5:].decode('ascii')) for s in data if s.startswith(b'tree ')]
        return dict(tree=tree,parents=[valid(s[7:].decode('ascii')) for s in data if s.startswith(b'parent ')])
    nodes={base:read(base)}
    pending=list(tips)
    while pending:
        tip=pending.pop()
        if tip in nodes:continue
        if len(nodes)>=33:raise ValueError('history exceeds review bound')
        node=nodes[tip]=read(tip)
        if not node['parents']:raise ValueError('unrelated root')
        pending.extend(node['parents'])
    return dict(base=base,nodes=nodes,merges=[k for k,v in nodes.items() if k!=base and len(v['parents'])>1],
                additional=sorted(set(nodes)-set(tips)-{base}),status='inventory_only')
if __name__=='__main__':
    try:print(json.dumps(inspect(*sys.argv[1:]),sort_keys=True))
    except Exception:sys.exit('INVENTORY_BLOCKED check local objects, base and review bound')
