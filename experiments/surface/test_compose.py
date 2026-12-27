from compose import compose,run
import tempfile,sys
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    repo=root/'fixture source'
    repo.mkdir()
    def git(*args):return run(repo,'git',*args)
    git('init','-q')
    git('config','user.name','fixture')
    git('config','user.email','fixture@example.invalid')
    (repo/'Cargo.toml').write_text('[workspace]\nresolver="2"\nmembers=["crates/*"]')
    def crate(name):
        p=repo/'crates'/name
        (p/'src').mkdir(parents=True)
        (p/'Cargo.toml').write_text('[package]\nname="'+name+'"\nversion="0.1.0"\nedition="2021"')
        (p/'src/main.rs').write_text('fn main() {}')
        return p
    attach=crate('ironrdp-agent')/'src/attach.rs'
    attach.write_bytes(Path(sys.argv[1]).read_bytes())
    git('add','.');git('commit','-qm','base')
    base=git('rev-parse','HEAD')
    crate('ironrdp-native-attach')
    run(repo,'cargo','generate-lockfile','--offline')
    git('add','.');git('commit','-qm','viewer fixture')
    head=git('rev-parse','HEAD')
    (repo/'untracked').write_text('must stay local')
    out=root/'test output'
    result=compose(repo,out,base,head)
    assert len(result['binaries'])==2 and not (out/'untracked').exists()
    assert 'SurfaceMetrics' in (out/attach.relative_to(repo)).read_text()
    assert 'SurfaceMetrics' not in attach.read_text() and git('rev-parse','HEAD')==head
    for where,parent,tip in [(out,base,head),(root/'bad',head,head),(root/'bad',base,'HEAD'),(repo/'nested',base,head)]:
        try:compose(repo,where,parent,tip)
        except ValueError:continue
        raise AssertionError('unsafe composition accepted')
    print('PASS synthetic crates, pinned upstream patch, source isolation and four rejects')
