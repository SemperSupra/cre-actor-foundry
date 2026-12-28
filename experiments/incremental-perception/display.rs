//! Bounded sampled display history. One owner per surface epoch.
//! Intervals are durations of observed samples, not proof of continuous visibility.
//! Supply packed 0x00RRGGBB. Retire on unknown intervals or discontinuity.
#[derive(Clone, Copy, Default)]
struct Pixel { first:u32, other:u32, first_ms:u32, run:u32 }
#[derive(Debug,PartialEq,Eq)]
pub struct Evidence {
    pub stable:bool, pub run_ms:u32, pub dominant:Option<(u32,u32)>, pub overflow:bool
}
pub struct History {
    epoch:u64, next:u64, width:usize, height:usize, elapsed:u32, valid:bool,
    pixels:Vec<Pixel>, previous:Vec<u32>, tiles:Vec<u64>, recent:Vec<u32>, marked:Vec<bool>
}
impl History {
    pub fn new(epoch:u64,width:usize,height:usize)->Option<Self>{
        let n=width.checked_mul(height)?;
        if n==0 || n>3840*2160{return None}
        let tiles=width.div_ceil(64)*height.div_ceil(64);
        Some(Self{epoch,next:0,width,height,elapsed:0,valid:true,
             pixels:vec![Pixel::default();n],previous:vec![0;n],
             tiles:vec![0;tiles],recent:vec![0;tiles*300],marked:vec![false;tiles]})
    }
    pub fn retire(&mut self){
        self.valid=false;self.pixels.fill(Pixel::default());self.previous.fill(0);
        self.recent.fill(0);self.tiles.fill(0);self.marked.fill(false);
    }
    pub fn observe(&mut self,epoch:u64,seq:u64,rgb:&[u32],ms:u32)->bool{
        if !self.valid || epoch!=self.epoch || seq!=self.next || ms==0 ||
           self.elapsed.checked_add(ms).is_none() || rgb.len()!=self.width*self.height ||
           rgb.iter().any(|&v|v>0xffffff){self.retire();return false}
        let start=(self.elapsed/1000) as usize;
        let size=self.tiles.len();
        if self.elapsed>0 && self.elapsed%1000==0{let j=(start%300)*size;self.recent[j..j+size].fill(0)}
        self.marked.fill(false);
        for (i,&c) in rgb.iter().enumerate(){
            let p=&mut self.pixels[i];
            if seq==0{p.first=c;p.other=u32::MAX}
            if seq>0 && self.previous[i]!=c{
                self.marked[(i/self.width/64)*self.width.div_ceil(64)+(i%self.width)/64]=true;
                p.run=0;
            }
            p.run+=ms;
            self.previous[i]=c;
            if c==p.first {p.first_ms+=ms}
            else if p.other==u32::MAX{p.other=c}
            else if p.other!=c{p.other=u32::MAX-1}
        }
        for (i,&hit) in self.marked.iter().enumerate(){
            if hit{self.tiles[i]+=1;self.recent[(start%300)*size+i]+=1}
        }
        self.elapsed+=ms;
        let end=((self.elapsed-1)/1000) as usize;
        if end-start>=300{self.recent.fill(0)}
        else{for s in start+1..=end{let j=(s%300)*size;self.recent[j..j+size].fill(0)}}
        self.next+=1;true
    }
    pub fn pixel(&self,i:usize)->Option<Evidence>{
        if !self.valid||self.next==0{return None}
        let p=self.pixels.get(i)?;
        let other_ms=self.elapsed-p.first_ms;
        let overflow=p.other==u32::MAX-1;
        let dominant=if overflow || p.first_ms==other_ms {None}
            else if p.first_ms>other_ms{Some((p.first,p.first_ms))}
            else{Some((p.other,other_ms))};
        Some(Evidence{stable:p.first_ms==self.elapsed,run_ms:p.run,dominant,overflow})
    }
    pub fn heat(&self,i:usize,seconds:usize,half:u32)->Option<(u64,f64)>{
        if !self.valid||self.next==0||seconds==0||seconds>300{return None}
        let total=*self.tiles.get(i)?;
        let now=((self.elapsed-1)/1000) as usize;
        let mut sum=0.;
        for age in 0..seconds.min(now+1){
            let v=self.recent[((now-age)%300)*self.tiles.len()+i] as f64;
            sum+=if half==0{v}else{v*2f64.powf(-(age as f64)/half as f64)}
        }
        Some((total,sum))
    }
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Layer { Minute, FiveMinutes, Total, Stable, Dominant, Share }
impl Layer {
    pub fn next(self)->Self{
        match self {
            Self::Minute=>Self::FiveMinutes,Self::FiveMinutes=>Self::Total,
            Self::Total=>Self::Stable,Self::Stable=>Self::Dominant,
            Self::Dominant=>Self::Share,Self::Share=>Self::Minute,
        }
    }
}
impl History {
    /// Diagnostic output only. Pink denotes a tie or unsupported color diversity.
    pub fn render(&self,layer:Layer,half:u32)->Option<Vec<u32>>{
        if !self.valid || self.next==0{return None}
        let mut out=vec![0;self.pixels.len()];
        if matches!(layer,Layer::Minute|Layer::FiveMinutes|Layer::Total){
            let mut colors=Vec::with_capacity(self.tiles.len());
            let mut values=Vec::with_capacity(self.tiles.len());
            for i in 0..self.tiles.len(){
                let (total,rolling)=self.heat(i,if layer==Layer::Minute{60}else{300},half)?;
                values.push(if layer==Layer::Total{total as f64}else{rolling});
            }
            // Fixed rolling scale saturates at 60 weighted changed samples.
            let ceiling=if layer==Layer::Total{values.iter().copied().fold(1.,f64::max)}else{60.};
            for v in values{
                let level=(255.*(v/ceiling).min(1.).sqrt()) as u32;
                colors.push((level<<16)|(255u32.saturating_sub(level.abs_diff(128)*2)<<8)|(255-level));
            }
            for (i,p) in out.iter_mut().enumerate(){
                *p=colors[(i/self.width/64)*self.width.div_ceil(64)+(i%self.width)/64];
            }
        }else{
            for (i,c) in out.iter_mut().enumerate(){
                let p=self.pixel(i)?;
                *c=match layer{
                    Layer::Stable=>if p.stable{0x62e2c7}else{0x0c1929},
                    Layer::Dominant=>p.dominant.map_or(0xff4aa4,|v|v.0),
                    Layer::Share=>p.dominant.map_or(0xff4aa4,|(_,n)|{
                        let k=(255*n as u64/self.elapsed as u64) as u32;
                        k*0x010101
                    }),
                    _=>return None,
                }
            }
        }
        Some(out)
    }
}

/// Sample on delivery, account the preceding image only after its duration is known.
pub struct Monitor {
    layer: Layer,
    previous: Option<(usize,usize,u64,u64)>,
    history: Option<History>,
    ticks:u64,
    pub half:u32,
}
impl Default for Monitor{
    fn default()->Self{Self{layer:Layer::Minute,previous:None,history:None,ticks:0,half:30}}
}
impl Monitor{
    pub fn clear(&mut self){
        if let Some(h)=self.history.as_mut(){h.retire()}
        self.history=None;self.previous=None;self.ticks=0;
    }
    pub fn cycle(&mut self){self.layer=self.layer.next()}
    pub fn layer(&self)->Layer{self.layer}
    pub fn image(&self)->Option<(usize,usize,Vec<u32>)>{
        let h=self.history.as_ref()?;
        Some((h.width,h.height,h.render(self.layer,self.half)?))
    }
    pub fn sample(&mut self,w:usize,h:usize,number:u64,now_ms:u64,prior:Option<&[u32]>){
        let old=self.previous.take();
        if let (Some((a,b,n,then)),Some(pixels))=(old,prior){
            let span=now_ms.saturating_sub(then);
            if w==a && h==b && n.checked_add(1)==Some(number) && (1..=2000).contains(&span){
                if self.history.is_none(){self.history=History::new(0,w,h)}
                if self.history.as_mut().is_some_and(|s|s.observe(0,self.ticks,pixels,span as u32)){
                    self.ticks+=1;
                    self.previous=Some((w,h,number,now_ms));return
                }
            }
        }
        self.clear();self.previous=Some((w,h,number,now_ms));
    }
}
