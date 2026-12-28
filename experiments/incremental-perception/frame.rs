//! Ordered, packed RGB24 updates. Coordinates and extents are in pixels.
//! A new instance owns the complete reference at sequence 0. On rejection,
//! no bytes or counters change. Suspend consumers until the missing batch
//! can be replayed in order or replace the instance from a fresh full frame.
//! Start a new instance on resize, reference loss, or sequence exhaustion.

#[derive(Clone, Copy, Debug)]
pub enum Op<'a> {
    /// Exactly w * h * 3 bytes, packed top to bottom without row padding.
    Patch { x: usize, y: usize, w: usize, h: usize, data: &'a [u8] },
    /// Copy the source as it exists immediately before this operation.
    /// Source pixels that fall outside the destination remain unchanged.
    Move { sx: usize, sy: usize, x: usize, y: usize, w: usize, h: usize },
}

pub struct Frame {
    width: usize,
    height: usize,
    bytes: Vec<u8>,
    last: u64,
}

impl Frame {
    pub fn new(width: usize, height: usize, pixels: Vec<u8>) -> Result<Self, &'static str> {
        let expected = width.checked_mul(height).and_then(|n| n.checked_mul(3));
        if pixels.is_empty() || expected != Some(pixels.len()) {
            return Err("invalid reference size");
        }
        Ok(Self { width, height, bytes: pixels, last: 0 })
    }

    pub fn replace(&mut self, seq:u64, bytes:Vec<u8>) -> Result<(), &'static str> {
        if bytes.len()!=self.bytes.len() || self.last.checked_add(1)!=Some(seq) {
            return Err("invalid full replacement");
        }
        self.bytes=bytes;
        self.last=seq;
        Ok(())
    }

    pub fn pixels(&self) -> &[u8] {
        &self.bytes
    }

    fn check(&self, x: usize, y: usize, w: usize, h: usize) -> Result<(), &'static str> {
        if w == 0 || h == 0 || w > self.width || h > self.height ||
            x > self.width - w || y > self.height - h {
            return Err("invalid rectangle");
        }
        Ok(())
    }

    /// The entire batch is validated before any mutation. An empty batch
    /// advances sequence order only. It cannot certify display freshness.
    pub fn apply(&mut self, seq: u64, ops: &[Op<'_>]) -> Result<(), &'static str> {
        if self.last.checked_add(1) != Some(seq) {
            return Err("unexpected sequence");
        }
        for &op in ops {
            match op {
                Op::Patch { x, y, w, h, data } => {
                    self.check(x, y, w, h)?;
                    // Each extent is bounded by the validated reference.
                    if data.len() != w * h * 3 {
                        return Err("invalid patch size");
                    }
                }
                Op::Move { sx, sy, x, y, w, h } => {
                    self.check(sx, sy, w, h)?;
                    self.check(x, y, w, h)?;
                }
            }
        }
        let stride = self.width * 3;
        for &op in ops {
            match op {
                Op::Patch { x, y, w, h, data } => {
                    let start = y * stride + x * 3;
                    let len = w * 3;
                    if len == stride {
                        self.bytes[start..start + h * stride].copy_from_slice(data);
                    } else {
                        for (i, row) in data.chunks_exact(len).enumerate() {
                            let dst = start + i * stride;
                            self.bytes[dst..dst + len].copy_from_slice(row);
                        }
                    }
                }
                Op::Move { sx, sy, x, y, w, h } => {
                    let src = sy * stride + sx * 3;
                    let dst = y * stride + x * 3;
                    let len = w * 3;
                    if src == dst {
                        continue;
                    }
                    if len == stride {
                        self.bytes.copy_within(src..src + h * stride, dst);
                    } else {
                        // Copy downwards moves bottom-up. copy_within also
                        // handles horizontal overlap inside a single row.
                        for i in 0..h {
                            let offset = (if y > sy { h - 1 - i } else { i }) * stride;
                            let from = src + offset;
                            self.bytes.copy_within(from..from + len, dst + offset);
                        }
                    }
                }
            }
        }
        self.last = seq;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::{Frame, Op::{Move, Patch}};

    #[test]
    fn rejects_bad_reference() {
        for (w, h) in [(0, 0), (1, 0), (0, 1), (usize::MAX, 2), (usize::MAX, 1)] {
            assert!(Frame::new(w, h, vec![]).is_err());
        }
        assert!(Frame::new(1, 1, vec![1, 2]).is_err());
    }

    #[test]
    fn sequence_and_recovery() {
        let mut f = Frame::new(1, 1, vec![0; 3]).unwrap();
        let change = [Patch { x: 0, y: 0, w: 1, h: 1, data: &[8, 7, 6] }];
        for bad in [0, 2, u64::MAX] {
            assert!(f.apply(bad, &change).is_err());
            assert_eq!(f.pixels(), &[0; 3]);
        }
        f.apply(1, &[]).unwrap();
        assert!(f.apply(1, &change).is_err());
        f.apply(2, &change).unwrap();
        assert_eq!(f.pixels(), &[8, 7, 6]);
        f.last = u64::MAX;
        assert!(f.apply(0, &[]).is_err());
    }

    #[test]
    fn invalid_tail_rolls_back_whole_batch() {
        let mut f = Frame::new(2, 2, vec![0; 12]).unwrap();
        let first = Patch { x: 0, y: 0, w: 2, h: 2, data: &[1; 12] };
        for bad in [
            Patch { x: 2, y: 0, w: 1, h: 1, data: &[1; 3] },
            Patch { x: 0, y: 0, w: 1, h: 1, data: &[1; 4] },
            Patch { x: 0, y: 0, w: 0, h: 1, data: &[] },
            Patch { x: 0, y: 0, w: 1, h: usize::MAX, data: &[] },
            Move { sx: usize::MAX, sy: 0, x: 0, y: 0, w: 1, h: 1 },
            Move { sx: 0, sy: 0, x: 0, y: usize::MAX, w: 1, h: 1 },
        ] {
            assert!(f.apply(1, &[first, bad]).is_err());
            assert_eq!(f.pixels(), &[0; 12]);
        }
        f.apply(1, &[first]).unwrap();
        assert_eq!(f.pixels(), &[1; 12]);
    }

    #[test]
    fn ordered_patch_move_patch() {
        let mut f = Frame::new(2, 2, vec![0; 12]).unwrap();
        let ptr = f.pixels().as_ptr();
        f.apply(1, &[
            Patch { x: 0, y: 0, w: 1, h: 2, data: &[1, 2, 3, 4, 5, 6] },
            Move { sx: 0, sy: 0, x: 1, y: 0, w: 1, h: 2 },
            Patch { x: 1, y: 1, w: 1, h: 1, data: &[7, 8, 9] },
        ]).unwrap();
        assert_eq!(f.pixels(), &[1,2,3,1,2,3,4,5,6,7,8,9]);
        assert_eq!(ptr, f.pixels().as_ptr());
    }

    #[test]
    fn every_move_on_small_grid_matches_immutable_source() {
        let (width, height) = (5usize, 4usize);
        let source: Vec<u8> = (0..60).collect();
        let mut cases = 0;
        for h in 1..=height {
            for w in 1..=width {
                let origins = || (0..=height-h).flat_map(|y| (0..=width-w).map(move |x| (x,y)));
                for (sx,sy) in origins() {
                    for (x,y) in origins() {
                        let mut f = Frame::new(width, height, source.clone()).unwrap();
                        let mut expected = source.clone();
                        for dy in 0..h {
                            for dx in 0..w {
                                let src = 3*((sy+dy)*width + sx+dx);
                                let dst = 3*((y+dy)*width + x+dx);
                                expected[dst..dst+3].copy_from_slice(&source[src..src+3]);
                            }
                        }
                        f.apply(1, &[Move {sx,sy,x,y,w,h}]).unwrap();
                        assert_eq!(f.pixels(), expected.as_slice());
                        cases += 1;
                    }
                }
            }
        }
        assert_eq!(cases, 1650);
    }
}
