//! Offline fixed-size synthetic fixture. Emits PGM files for OCR checks.
use incremental_perception::{Perception, Region, Format, LayoutMemory};
use std::io::{self, Read, Write};
fn main() -> io::Result<()> {
    let (w,h)=(960usize,576usize);
    let mut input=io::stdin().lock();
    let mut gray=vec![0u8;w*h];
    input.read_exact(&mut gray)?;
    let rgb=gray.iter().flat_map(|&v|[v,v,v]).collect();
    let mut p=Perception::new(w,h,rgb).unwrap();
    let scopes:Vec<_>=(0..12).map(|row|Region{x:0,y:row*48,w,h:48}).collect();
    let mut memory=LayoutMemory::new(1,[w,h],Format::Gray8,scopes,32).unwrap();
    let mut count=0;
    for seq in 0..25u64 {
        if seq>0 { input.read_exact(&mut gray)?; }
        let previous=(seq>0).then(||p.image().unwrap().1);
        // These synthetic rows have stable layout identities. Actual OCR is
        // performed independently on each requested row in the Python verifier.
        let mut ids=Vec::new();
        let hints=memory.observe(1,seq,previous,&gray,|row,_| {
            ids.push(row);
            Some(row as u64)
        }).unwrap();
        assert!(hints.iter().enumerate().all(|(i,h)|h.unwrap().key==i as u64));
        if seq>0 {
            let mut rows=Vec::new();
            for &row in &ids {
                let range=row*w*48..(row+1)*w*48;
                let bytes=gray[range].iter().flat_map(|&v|[v,v,v]).collect::<Vec<_>>();
                rows.push((row,bytes));
            }
            let patches=rows.iter().map(|(row,data)|incremental_perception::Op::Patch{x:0,y:row*48,w,h:48,data}).collect::<Vec<_>>();
            let regions=p.update(seq,&patches).unwrap();
            for (row,_) in rows {
                assert!(regions.iter().any(|r|r.y < (row+1)*48 && r.y+r.h>row*48));
            }
        }
        let cached=p.image().unwrap().1;
        assert_eq!(cached,gray);
        if !ids.is_empty() {
            let mut file=std::fs::File::create(format!("crop-{seq}.pgm"))?;
            write!(file,"P5\n{} {}\n255\n",w,48*ids.len())?;
            for &n in &ids {file.write_all(&cached[n*w*48..(n+1)*w*48])?;}
            println!("{seq} {:?}",ids);
            count+=1;
        }
    }
    assert_eq!(count,19);
    Ok(())
}
