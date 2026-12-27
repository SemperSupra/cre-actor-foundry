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

    file=repo/'crates/ironrdp-native-attach/src/main.rs'
    file.write_text('fn main() { /* revision two */ }')
    git('commit','-qam','second revision')
    tip=git('rev-parse','HEAD')
    result=compose(repo,root/'pair',base,tip,head)
    assert result['chain']==[base,head,tip] and result['tree']==git('rev-parse','HEAD^{tree}')
    for pins in [(base,tip),(base,tip,head,head),(base,head,tip)]:
        try:compose(repo,root/'reject',*pins)
        except ValueError:continue
        raise AssertionError('unexpected lineage')
    git('commit','--allow-empty','-qm','unreviewed')
    hidden=git('rev-parse','HEAD')
    git('commit','--allow-empty','-qm','later')
    latest=git('rev-parse','HEAD')
    try:compose(repo,root/'reject',base,latest,head,tip)
    except ValueError:pass
    else:raise AssertionError('unreviewed intermediate')
    assert not (root/'reject').exists()
    print('PASS explicit chain, omitted, duplicate, reordered and unreviewed rejects')

    from ancestry import inspect
    git('checkout','-qb','side',head)
    git('commit','--allow-empty','-qm','side')
    side=git('rev-parse','HEAD')
    git('merge','--no-ff','-qm','merge',latest)
    both=git('rev-parse','HEAD')
    git('replace',tip,side)
    report=inspect(repo,base,head,tip,latest,side,both)
    assert report['additional']==[hidden] and report['merges']==[both]
    assert report['nodes'][both]['parents']==[side,latest]
    assert report['nodes'][tip]['tree']==result['tree']
    assert git('rev-parse','HEAD')==both
    for bad in [(base,'HEAD'),(base,tip,tip),(side,latest)]:
        try:inspect(repo,*bad)
        except ValueError:continue
        raise AssertionError('unsafe inventory')
    print('PASS read-only inventory, hidden node, divergent histories, merge, replacement and rejects')

    import pair,json
    # Distinct committed trees. A deliberately wrong digest must prevent admission.
    assert not pair.build(repo,repo,root/'two tips',base,tip,head,'0'*64,'0'*64)
    receipt=json.loads((root/'two tips'/'pair.json').read_text())
    assert receipt['stage']=='review_required'
    assert receipt['ironrdp-agent']['commit']==head
    assert receipt['ironrdp-native-attach']['tree']==result['tree']
    assert git('rev-parse','HEAD')==both
    print('PASS split build, exact tips, hash divergence and unchanged source')

    vt=result['tree']
    dt=git('rev-parse',head+'^{tree}')
    for pins in [(vt,), (dt,vt), (vt,vt), (dt,dt)]:
        try:pair.build(repo,repo,root/'mismatch',base,tip,head,'0'*64,'0'*64,*pins)
        except ValueError:pass
        else:raise AssertionError('bad tree accepted')
        assert not (root/'mismatch').exists()
    assert not pair.build(repo,repo,root/'tree verified',base,tip,head,'0'*64,'0'*64,vt,dt)
    print('PASS tree preflight, four early refusals and separate binary mismatch')
