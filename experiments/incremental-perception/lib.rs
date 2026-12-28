//! Ordered RGB updates and bounded analysis of the affected tiles.
//! An error invalidates observation until a new full image is supplied.
pub mod display;
mod frame;
mod scopes;
mod memory;
pub use memory::{LayoutMemory, Hint};
pub use scopes::{changed_scopes, Format};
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
    /// Transfer ownership of a full redraw without a second RGB copy.
    pub fn replace(&mut self, seq:u64, rgb:Vec<u8>) -> Result<(), &'static str> {
        if !self.valid {return Err("full reference required")}
        self.valid=false;
        self.frame.replace(seq,rgb)?;
        luma(self.frame.pixels(),&mut self.gray);
        self.regions.clear();
        self.regions.push(Region{x:0,y:0,w:self.width,h:self.height});
        self.valid=true;
        Ok(())
    }
    /// Outputs are areas recomputed. A leading full-width Move reuses cached luma.
    /// Consumers must also apply that Move or invalidate its destination independently.
    /// Always apply every input operation before publishing a completed batch.
    pub fn update(&mut self, seq:u64, ops:&[Op<'_>]) -> Result<&[Region],&'static str> {
        if !self.valid {return Err("full reference required")}
        self.valid=false;
        self.frame.apply(seq,ops)?;
        self.regions.clear();
        let cols=self.width.div_ceil(TILE);
        let mut count=0;
        let mut remaining=ops;
        if let Some(&Op::Move{sx:0,sy,x:0,y,w,h})=ops.first() {
            if w==self.width {
                self.gray.copy_within(sy*w..(sy+h)*w,y*w);
                remaining=&ops[1..];
            }
        }
        for op in remaining {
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

/// Convert a packed rectangle of numeric 0x00RRGGBB pixels, inclusive bounds.
/// Sequence metadata must be assigned before the first queue, never after loss.
impl Perception {
    pub fn update_words(&mut self, seq:u64, extent:[usize;2], bounds:[usize;4], words:&[u32])
        -> Result<&[Region], &'static str> {
        let [x,y,right,bottom]=bounds;
        if !self.valid || extent!=[self.width,self.height] || x>right || y>bottom ||
            right>=self.width || bottom>=self.height {
            self.valid=false;
            return Err("invalid extent or bounds");
        }
        let (w,h)=(right-x+1,bottom-y+1);
        if words.len()!=w*h || words.iter().any(|&v| v>0xffffff) {
            self.valid=false;
            return Err("invalid RGB words");
        }
        let mut bytes=Vec::with_capacity(words.len()*3);
        for &v in words {bytes.extend_from_slice(&[(v>>16) as u8,(v>>8) as u8,v as u8]);}
        self.update(seq,&[Op::Patch{x,y,w,h,data:&bytes}])
    }
}
#[cfg(test)]
mod word_tests {
    use super::*;
    #[test] fn packed_and_inclusive() {
        let mut p=Perception::new(79,43,vec![0;79*43*3]).unwrap();
        let mut truth=vec![0;79*43*3];
        for i in 1..=1000usize {
            let w=i%13+1;
            let h=i%7+1;
            let x=(i*17)%(80-w);
            let y=(i*43)%(44-h);
            let words:Vec<u32>=(0..w*h).map(|k|((k+i*191) as u32*71)&0xffffff).collect();
            p.update_words(i as u64,[79,43],[x,y,x+w-1,y+h-1],&words).unwrap();
            for (k,v) in words.iter().enumerate() {
                let j=3*((y+k/w)*79+x+k%w);
                truth[j..j+3].copy_from_slice(&v.to_be_bytes()[1..]);
            }
            assert_eq!(p.image().unwrap().0,truth);
        }
    }
    #[test] fn reject_bad_input() {
        for (extent,bounds,v) in [
            ([1,1],[0,0,0,0],vec![0x01000000]),
            ([1,1],[0,0,0,0],vec![]),
            ([1,1],[0,0,usize::MAX,0],vec![0]),
            ([2,1],[0,0,0,0],vec![0]),
        ] {
            let mut p=Perception::new(1,1,vec![0;3]).unwrap();
            assert!(p.update_words(1,extent,bounds,&v).is_err());
            assert!(p.image().is_none());
        }
    }
}
