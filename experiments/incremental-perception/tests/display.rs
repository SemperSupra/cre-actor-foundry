use incremental_perception::display::History;
#[test]
fn enumeration(){
 for bits in 0..1024{
    let mut h=History::new(1,1,1).unwrap();
    let mut totals=[0;2];let mut prev=2;let mut run=0;let mut hits=0;
    for i in 0..10{
        let c=(bits>>i)&1u32;
        let ms=(i+1) as u32;
        if c!=prev{run=0;if i>0{hits+=1}}
        run+=ms;prev=c;totals[c as usize]+=ms;
        assert!(h.observe(1,i,&[c],ms));
        let p=h.pixel(0).unwrap();
        assert_eq!(p.run_ms,run);assert_eq!(p.stable,totals.contains(&0));
        assert_eq!(p.dominant,if totals[0]==totals[1]{None}else{Some(((totals[1]>totals[0]) as u32,*totals.iter().max().unwrap()))});
        assert_eq!(h.heat(0,60,0),Some((hits,hits as f64)));
    }
 }
}
#[test]
fn loss(){
 for (epoch,seq,px,ms) in [(0,1,0,1),(1,2,0,1),(1,0,0,1),(1,1,0,0),(1,1,0x1000000,1),(1,1,0,u32::MAX)]{
    let mut h=History::new(1,1,1).unwrap();
    assert!(h.observe(1,0,&[0],1));assert!(!h.observe(epoch,seq,&[px],ms));
    assert!(h.pixel(0).is_none()&&h.heat(0,60,0).is_none());
    assert!(!h.observe(1,1,&[1],1));
 }
}
#[test]
fn tiles(){
 let mut h=History::new(1,65,1).unwrap();
 let mut f=[0;65];assert!(h.observe(1,0,&f,1000));
 f[0]=1;f[63]=2;assert!(h.observe(1,1,&f,1000));
 assert_eq!(h.heat(0,60,0),Some((1,1.)));assert_eq!(h.heat(1,60,0),Some((0,0.)));
 assert!(h.observe(1,2,&f,30000));assert_eq!(h.heat(0,60,30),Some((1,0.5)));
 f[0]=2;assert!(h.observe(1,3,&f,269000));
 assert!(h.pixel(0).unwrap().overflow);assert!(h.pixel(0).unwrap().dominant.is_none());
 assert!(h.observe(1,4,&f,1000));assert_eq!(h.heat(0,300,0),Some((2,1.)));
 assert!(h.observe(1,5,&f,300000));assert_eq!(h.heat(0,300,0),Some((2,0.)));
}
#[test]
fn dimensions(){
 assert!(History::new(1,usize::MAX,2).is_none());
 let mut h=History::new(1,1920,1080).unwrap();
 let mut f=vec![0;1920*1080];
 let now=std::time::Instant::now();
 for n in 0..30{f[n]=1;assert!(h.observe(1,n as u64,&f,33))}
 assert_eq!(h.heat(0,60,0),Some((29,29.)));
 println!("30 observations 1080p {:?}",now.elapsed());
}
#[test]
fn layers_and_ties(){
 use incremental_perception::display::Layer;
 let mut h=History::new(1,2,1).unwrap();
 assert!(h.render(Layer::Total,0).is_none());
 assert!(h.observe(1,0,&[0x888888,1],1000));
 assert!(h.observe(1,1,&[0x888888,2],1000));
 assert_eq!(h.render(Layer::Dominant,0).unwrap(),[0x888888,0xff4aa4]);
 assert_eq!(h.render(Layer::Share,0).unwrap(),[0xffffff,0xff4aa4]);
 assert_eq!(h.render(Layer::Stable,0).unwrap(),[0x62e2c7,0x0c1929]);
 let mut layer=Layer::Minute;
 for _ in 0..6{assert_eq!(h.render(layer,30).unwrap().len(),2);layer=layer.next()}
 assert_eq!(layer,Layer::Minute);
 let before=h.render(layer,30);
 assert!(h.observe(1,2,&[0x888888,2],30000));
 assert_ne!(before,h.render(layer,30));
 assert_eq!(h.render(Layer::Dominant,0).unwrap(),[0x888888,2]);
 h.retire();assert!(h.render(layer,30).is_none());
}
#[test]
fn continuity(){
 use incremental_perception::display::Monitor;
 let mut m=Monitor::default();
 m.sample(2,1,1,0,None);assert!(m.image().is_none());
 m.sample(2,1,2,100,Some(&[1,2]));assert!(m.image().is_some());
 m.sample(2,1,4,110,Some(&[1,2]));assert!(m.image().is_none());
 m.sample(2,1,5,120,Some(&[1,2]));assert!(m.image().is_some());
 m.sample(1,1,6,130,Some(&[1,2]));assert!(m.image().is_none());
 m.sample(1,1,7,5000,Some(&[1]));assert!(m.image().is_none());
 m.sample(1,1,8,5080,Some(&[1]));m.cycle();assert!(m.image().is_some());
 m.clear();assert!(m.image().is_none());
}
