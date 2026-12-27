mod seat;
mod router;
#[derive(Default)]
struct Receiver { active:u16, peak:u32, sequence:u32 }
impl Receiver {
    fn apply(&mut self, seq:u32, points:&[(u8,u16,u16)], release:bool)->bool{
        if seq!=self.sequence+1||points.is_empty()||points.len()>10{return false}
        let mut mask=0u16;
        for &(id,x,y) in points {
            if id>=10||x>=1024||y>=768||mask&(1<<id)!=0{return false}
            mask|=1<<id;
        }
        if self.active!=0 && mask!=self.active || release && self.active==0{return false}
        self.active=if release {0}else{mask};
        self.peak=self.peak.max(self.active.count_ones());
        self.sequence=seq;
        true
    }
}
#[test]
fn lifecycle(){
    for count in [1u8,2,5,10] {
        let mut receiver=Receiver::default();
        let mut p:Vec<_>=(0..count).map(|i|(i,40+90*i as u16,200)).collect();
        assert!(receiver.apply(1,&p,false));
        assert_eq!(receiver.peak,count as u32);
        p.reverse();
        for row in &mut p {row.2+=100;}
        assert!(receiver.apply(2,&p,false));
        assert!(!receiver.apply(2,&p,false));
        let mut bad=p.clone();bad.push(p[0]);
        assert!(!receiver.apply(3,&bad,false));
        assert!(receiver.apply(3,&p,true));
        assert_eq!(receiver.active,0);
        assert!(!receiver.apply(4,&p,true));
    }
}
