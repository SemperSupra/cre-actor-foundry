use crate::{changed_scopes, Format, Region};

/// Planning evidence only. A hint never proves focus, visibility or permission.
/// The key is an opaque local object identifier. No pixels or text are retained.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Hint {
    pub key: u64,
    pub bounds: Region,
    pub recognized_at: u64,
}

/// One fixed layout per instance. Replace on navigation, scale, occlusion,
/// composition, identity or reference changes. Never reuse an epoch.
/// Supply consecutive completed images from the same trusted producer.
/// A missing image, invalid frame or sequence error retires this instance.
/// Expiry is in frames, so the caller must separately handle wall-clock stalls.
pub struct LayoutMemory {
    epoch: u64,
    next: Option<u64>,
    extent: [usize; 2],
    format: Format,
    lifetime: u64,
    scopes: Vec<Region>,
    hints: Vec<Option<Hint>>,
}

impl LayoutMemory {
    pub fn new(epoch: u64, extent: [usize; 2], format: Format, scopes: Vec<Region>,
               lifetime: u64) -> Result<Self, &'static str> {
        if scopes.is_empty() || scopes.len() > 4096 || lifetime == 0 {
            return Err("invalid layout or lifetime");
        }
        let hints = vec![None; scopes.len()];
        Ok(Self { epoch, next: Some(0), extent, format, lifetime, scopes, hints })
    }

    /// Synchronously refresh changed, expired or unknown objects. The callback
    /// returns None on uncertainty. Only a successful pass exposes a borrowed view.
    pub fn observe(&mut self, epoch: u64, seq: u64, previous: Option<&[u8]>, current: &[u8],
                   mut recognize: impl FnMut(usize, Region) -> Option<u64>)
        -> Result<&[Option<Hint>], &'static str> {
        if self.next.take() != Some(seq) || epoch != self.epoch || previous.is_some() != (seq != 0) {
            return Err("fresh layout required");
        }
        let [w,h] = self.extent;
        let dirty = changed_scopes(w,h,self.format,previous,current,&self.scopes)?;
        for i in dirty { self.hints[i] = None; }
        for (i, slot) in self.hints.iter_mut().enumerate() {
            if slot.is_none_or(|hint| seq - hint.recognized_at >= self.lifetime) {
                let bounds = self.scopes[i];
                *slot = recognize(i, bounds).map(|key| Hint { key, bounds, recognized_at: seq });
            }
        }
        self.next = seq.checked_add(1);
        Ok(&self.hints)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Perception;
    fn layout() -> LayoutMemory {
        LayoutMemory::new(7,[2,1],Format::Rgb24,
            vec![Region{x:0,y:0,w:1,h:1},Region{x:1,y:0,w:1,h:1}],3).unwrap()
    }
    #[test]
    fn exact_repaint_and_expiry() {
        let mut m = layout();
        let image = [0;6];
        let mut calls = vec![];
        for seq in 0..7 {
            let hints = m.observe(7,seq,(seq>0).then_some(&image[..]),&image,
                |i,_| { calls.push((seq,i)); Some(i as u64) }).unwrap();
            assert_eq!(hints[1].unwrap().recognized_at, seq/3*3);
        }
        assert_eq!(calls, [(0,0),(0,1),(3,0),(3,1),(6,0),(6,1)]);
    }
    #[test]
    fn uncertainty_drops_old_identity_and_retries() {
        let mut m = layout();
        let a = [0;6];
        let b = [0,0,0,1,0,0];
        m.observe(7,0,None,&a,|_,_|Some(1)).unwrap();
        let out = m.observe(7,1,Some(&a),&b,|i,_| { assert_eq!(i,1); None }).unwrap();
        assert_eq!(out[1],None);
        let out = m.observe(7,2,Some(&b),&b,|i,_| { assert_eq!(i,1); Some(2) }).unwrap();
        assert_eq!(out[1].unwrap().key,2);
        assert_eq!(out[0].unwrap().recognized_at,0);
    }
    #[test]
    fn invalidation_latches() {
        let a = [0;6];
        for (epoch,seq,prev,cur) in [(8,1,Some(&a[..]),&a[..]),(7,2,Some(&a[..]),&a[..]),
            (7,1,None,&a[..]),(7,1,Some(&a[..]),&a[..5]),(7,0,None,&a[..])] {
            let mut m = layout();
            m.observe(7,0,None,&a,|_,_|Some(1)).unwrap();
            assert!(m.observe(epoch,seq,prev,cur,|_,_|panic!()).is_err());
            assert!(m.observe(7,1,Some(&a),&a,|_,_|panic!()).is_err());
        }
    }
    #[test]
    fn packed_updates_match_independent_full_scan() {
        let mut p = Perception::new(2,1,vec![0;6]).unwrap();
        let mut m = layout();
        let mut truth = [0u64;2];
        for seq in 0..=1000 {
            let old = p.image().unwrap().0.to_vec();
            if seq > 0 {
                let x = (seq%2) as usize;
                let v = (seq/5)%256;
                truth[x] = v;
                p.update_words(seq,[2,1],[x,0,x,0],&[(v as u32)<<16]).unwrap();
            }
            let now = p.image().unwrap().0;
            let hints = m.observe(7,seq,(seq>0).then_some(&old[..]),now,
                |_,r| Some(now[r.x*3] as u64)).unwrap();
            for i in 0..2 { assert_eq!(hints[i].unwrap().key,truth[i]); }
        }
    }
}
