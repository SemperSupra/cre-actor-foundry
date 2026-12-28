//! Ordered RGB updates and bounded analysis of the affected tiles.
//! An error invalidates observation until a new full image is supplied.
mod frame;
pub use frame::{Frame, Op};
const TILE: usize = 32;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Region {
    pub x: usize, pub y: usize, pub w: usize, pub h: usize
}

pub struct Perception {
    frame: Frame,
    width: usize,
    height: usize,
    gray: Vec<u8>,
    dirty: Vec<bool>,
    regions: Vec<Region>,
    valid: bool,
}

pub fn luma(rgb: &[u8], out: &mut [u8]) {
    assert_eq!(rgb.len(), out.len() * 3);
    for (px, tone) in rgb.chunks_exact(3).zip(out) {
        *tone = ((77*u16::from(px[0])+150*u16::from(px[1])+29*u16::from(px[2])) >> 8) as u8;
    }
}

impl Perception {
    pub fn new(width:usize, height:usize, rgb:Vec<u8>) -> Result<Self,&'static str> {
        let frame=Frame::new(width,height,rgb)?;
        let mut gray=vec![0;width*height];
        luma(frame.pixels(), &mut gray);
        let dirty=vec![false;width.div_ceil(TILE)*height.div_ceil(TILE)];
        Ok(Self{frame,width,height,gray,dirty,regions:vec![Region{x:0,y:0,w:width,h:height}],valid:true})
    }
    pub fn image(&self) -> Option<(&[u8], &[u8])> {
        self.valid.then_some((self.frame.pixels(),&self.gray))
    }
    /// Outputs are candidate areas for further work. A tile may contain unchanged pixels.
    /// Always apply every input operation before publishing a completed batch.
    pub fn update(&mut self, seq:u64, ops:&[Op<'_>]) -> Result<&[Region],&'static str> {
        if !self.valid {return Err("full reference required")}
        self.valid=false;
        self.frame.apply(seq,ops)?;
        self.regions.clear();
        let cols=self.width.div_ceil(TILE);
        let mut count=0;
        for op in ops {
            let (x,y,w,h)=match *op {
                Op::Patch{x,y,w,h,..}|Op::Move{x,y,w,h,..}=>(x,y,w,h),
            };
            for row in y/TILE..(y+h).div_ceil(TILE) {
                for col in x/TILE..(x+w).div_ceil(TILE) {
                    let i=row*cols+col;
                    if !self.dirty[i] {count+=1;self.dirty[i]=true;}
                }
            }
        }
        // Avoid fragmented processing when most of the image is dirty.
        if count*4>=self.dirty.len()*3 {
            self.regions.push(Region{x:0,y:0,w:self.width,h:self.height});
        } else if count>0 {
            for (row,line) in self.dirty.chunks(cols).enumerate() {
                let mut col=0;
                while col<cols {
                    if !line[col] {col+=1;continue}
                    let x=col*TILE;
                    while col<cols && line[col] {col+=1}
                    let y=row*TILE;
                    self.regions.push(Region{x,y,w:(col*TILE).min(self.width)-x,h:TILE.min(self.height-y)});
                }
            }
        }
        self.dirty.fill(false);
        for r in &self.regions {
            for row in r.y..r.y+r.h {
                let start=row*self.width+r.x;
                let end=start+r.w;
                luma(&self.frame.pixels()[3*start..3*end],&mut self.gray[start..end]);
            }
        }
        self.valid=true;
        Ok(&self.regions)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn overlap_and_edge() {
        let mut p=Perception::new(97,67,vec![0;97*67*3]).unwrap();
        let a=Op::Patch{x:96,y:66,w:1,h:1,data:&[255;3]};
        let b=Op::Patch{x:96,y:66,w:1,h:1,data:&[0,255,0]};
        assert_eq!(p.update(1,&[a,b]).unwrap(), &[Region{x:96,y:64,w:1,h:3}]);
        assert_eq!(p.image().unwrap().1.last(),Some(&149));
    }
    #[test] fn gap_invalidates() {
        let mut p=Perception::new(2,2,vec![0;12]).unwrap();
        assert!(p.update(2,&[]).is_err());
        assert!(p.image().is_none());
        assert!(p.update(1,&[]).is_err());
    }
    #[test] fn many_patches() {
        let mut p=Perception::new(127,75,vec![0;127*75*3]).unwrap();
        let mut truth=vec![0;127*75];
        for i in 1..=500usize {
            let x=(i*17)%127;
            let y=(i*37)%75;
            let data=[i as u8;3];
            truth[x+y*127]=i as u8;
            p.update(i as u64,&[Op::Patch{x,y,w:1,h:1,data:&data}]).unwrap();
            assert_eq!(p.image().unwrap().1,truth);
        }
    }
}
