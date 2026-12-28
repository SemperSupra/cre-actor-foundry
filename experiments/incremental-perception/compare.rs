use incremental_perception::{Perception,Op,luma};
use std::hint::black_box;
use std::time::Instant;
const W:usize=1920;
const H:usize=1080;
const N:usize=W*H;
fn run(name:&str,w:usize,h:usize,scroll:bool) {
    let mut origin:Vec<u8>=(0..N*3).map(|i|(i%251) as u8).collect();
    let mut p=Perception::new(W,H,origin.clone()).unwrap();
    let mut full=vec![0;N];
    let mut timings=[vec![],vec![]];
    let mut area=0;
    for i in 1..=104usize {
        let x=(i*17)%(W-w+1);
        let y=if scroll {H-h} else {(i*31)%(H-h+1)};
        let bytes=vec![(i*61) as u8;w*h*3];
        let mut batch=Vec::new();
        if scroll {
            let old=origin.clone();
            origin[..(H-h)*W*3].copy_from_slice(&old[h*W*3..]);
            batch.push(Op::Move{sx:0,sy:h,x:0,y:0,w:W,h:H-h});
        }
        if w!=0 {
            batch.push(Op::Patch{x,y,w,h,data:&bytes});
            for row in 0..h {
                let left=((y+row)*W+x)*3;
                origin[left..left+w*3].copy_from_slice(&bytes[row*w*3..(row+1)*w*3]);
            }
        }
        let mut owned=if name=="owned" {Some(origin.clone())} else {None};
        let words:Vec<_>=if name=="words" {bytes.chunks_exact(3).map(|p|u32::from_be_bytes([0,p[0],p[1],p[2]])).collect()} else {vec![]};
        for which in [i%2,1-i%2] {
            let start=Instant::now();
            let elapsed=if which==0 {
                luma(black_box(&origin),black_box(&mut full));
                black_box(&full);
                start.elapsed()
            } else {
                let regions=if let Some(rgb)=owned.take() {
                    p.replace(i as u64,black_box(rgb)).unwrap();
                    if i>8 {area+=N;}
                    &[][..]
                } else if name=="words" {
                    p.update_words(i as u64,[W,H],[x,y,x+w-1,y+h-1],black_box(&words)).unwrap()
                } else {
                    p.update(i as u64,black_box(&batch)).unwrap()
                };
                let elapsed=start.elapsed();
                if i>8 {area+=regions.iter().map(|r|r.w*r.h).sum::<usize>();}
                elapsed
            };
            if i>8 {timings[which].push(elapsed.as_nanos() as u64);}
        }
        let (rgb,gray)=p.image().unwrap();
        assert_eq!(rgb,origin.as_slice(),"rgb {name} {i}");
        assert_eq!(gray,full.as_slice(),"gray {name} {i}");
    }
    for t in &mut timings {t.sort_unstable();}
    let [a,b]=timings;
    println!("RESULT {name} n={} full_ns={} incremental_ns={} full_p95_ns={} incremental_p95_ns={} analyzed_pixels={} reference_pixels={} mismatches=0",a.len(),a[47],b[47],a[91],b[91],area,N*a.len());
}
fn main(){
    run("idle",0,0,false);
    run("caret",2,22,false);
    run("field",240,64,false);
    run("words",240,64,false);
    run("panel",640,360,false);
    run("scroll",W,32,true);
    run("redraw",W,H,false);
    run("owned",W,H,false);
}
