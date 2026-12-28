//! Offline fixed-size synthetic fixture. Emits PGM files for OCR checks.
use incremental_perception::Perception;
use std::io::{self, Read, Write};
fn main() -> io::Result<()> {
    let (w,h)=(960usize,576usize);
    let mut input=io::stdin().lock();
    let mut gray=vec![0u8;w*h];
    input.read_exact(&mut gray)?;
    let rgb=gray.iter().flat_map(|&v|[v,v,v]).collect();
    let mut p=Perception::new(w,h,rgb).unwrap();
    let mut count=0;
    for seq in 0..25u64 {
        let mut touched=vec![seq==0;12];
        if seq>0 {
            input.read_exact(&mut gray)?;
            let previous=p.image().unwrap().1;
            let mut rows=Vec::new();
            for row in 0..12 {
                let range=row*w*48..(row+1)*w*48;
                if previous[range.clone()]!=gray[range.clone()] {
                    let bytes=gray[range].iter().flat_map(|&v|[v,v,v]).collect::<Vec<_>>();
                    rows.push((row,bytes));
                }
            }
            let patches=rows.iter().map(|(row,data)|incremental_perception::Op::Patch{x:0,y:row*48,w,h:48,data}).collect::<Vec<_>>();
            let regions=p.update(seq,&patches).unwrap();
            for (row,_) in rows {
                assert!(regions.iter().any(|r|r.y < (row+1)*48 && r.y+r.h>row*48));
                touched[row]=true;
            }
        }
        let cached=p.image().unwrap().1;
        assert_eq!(cached,gray);
        if touched.iter().any(|&v|v) {
            let ids:Vec<_>=(0..12).filter(|&n|touched[n]).collect();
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
