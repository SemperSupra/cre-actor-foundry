from qualify import qualify
from pathlib import Path
import tempfile,subprocess,sys
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    src=root/'fixture repo'
    src.mkdir()
    def run(*cmd):return subprocess.check_output(cmd,cwd=src,text=True).strip()
    run('cargo','init','--name','fixture','--vcs','git','--bin','.')
    run('cargo','generate-lockfile','--offline')
    code="""fn main(){ panic!("release must never launch"); }
#[cfg(test)] mod tests {
    #[test] fn terminal_stop(){
        let (tx,rx)=std::sync::mpsc::channel::<u8>();
        let t=std::thread::spawn(move || {drop(rx);});
        t.join().unwrap();
        assert!(tx.send(1).is_err());
    }
    #[test] fn clean_exit(){ assert_eq!(2+2,4); }
}"""
    (src/'src/main.rs').write_text(code)
    run('git','add','.')
    run('git','-c','user.email=fixture@example.invalid','-c','user.name=fixture','commit','-qm','fixture')
    pin=run('git','rev-parse','HEAD')
    (src/'src/main.rs').write_text('compile_error!("dirty source");')
    if sys.argv[1]=='positive':
        qualify(src,root/'good',pin,'fixture',2,['tests::terminal_stop'])
        assert (root/'good/offline.json').is_file()
    else:
        for i,(ref,minimum,test) in enumerate([(pin,2,'tests::missing'),(pin,3,'tests::clean_exit'),('HEAD',2,'tests::clean_exit')]):
            output=root/str(i)
            try:qualify(src,output,ref,'fixture',minimum,[test])
            except ValueError as e:
                assert str(e)==('invalid test inventory' if i<2 else 'fresh sibling and full pin required')
            else:raise AssertionError('false pass')
            assert not (output/'offline.json').exists()
    print('PASS',sys.argv[1])
