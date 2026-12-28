use crate::Region;

#[derive(Clone, Copy)]
pub enum Format { Gray8, Rgb24 }

/// Return indices of whole known regions whose packed pixels differ, in input order.
/// Pass None at startup or after identity, layout, format or reference changes.
/// Use RGB for color-sensitive tasks. Only the supplied regions are examined.
/// Unknown coverage or an error requires full analysis by the caller.
/// Compare completed images, including moves, regardless of tile notifications.
pub fn changed_scopes(
    width: usize, height: usize, format: Format, previous: Option<&[u8]>,
    current: &[u8], scopes: &[Region],
) -> Result<Vec<usize>, &'static str> {
    let channels = match format { Format::Gray8 => 1, Format::Rgb24 => 3 };
    let size = width.checked_mul(height).and_then(|n| n.checked_mul(channels));
    if current.is_empty() || size != Some(current.len())
        || previous.is_some_and(|p| p.len() != current.len()) {
        return Err("invalid image");
    }
    if scopes.is_empty() { return Err("missing layout"); }
    let mut changed = Vec::new();
    for (i, &Region{x,y,w,h}) in scopes.iter().enumerate() {
        if w == 0 || h == 0 || x >= width || y >= height || w > width-x || h > height-y {
            return Err("invalid region");
        }
        let differs = previous.is_none_or(|old| {
            if w == width {
                let range = y*width*channels..(y+h)*width*channels;
                return old[range.clone()] != current[range];
            }
            (y..y+h).any(|row| {
                let start = (row*width+x)*channels;
                let range = start..start+w*channels;
                old[range.clone()] != current[range]
            })
        });
        if differs { changed.push(i); }
    }
    Ok(changed)
}

#[cfg(test)]
mod tests {
    use super::{changed_scopes, Format::*, Region};
    use crate::{Op, Perception};
    #[test]
    fn stable_layout() {
        let a = Region{x:1,y:0,w:2,h:2};
        let b = Region{x:2,y:1,w:2,h:1};
        let old = [0;8];
        let select = |p: Option<&[u8]>,cur: &[u8]| changed_scopes(4,2,Gray8,p,cur,&[a,b]).unwrap();
        assert_eq!(select(None,&old), [0,1]);
        assert!(select(Some(&old),&old).is_empty());
        for (i,expected) in [vec![],vec![0],vec![0],vec![],vec![],vec![0],vec![0,1],vec![1]].iter().enumerate() {
            let mut cur = old;
            cur[i] = 1;
            assert_eq!(&select(Some(&old),&cur),expected);
        }
    }
    #[test]
    fn same_gray_different_color() {
        let a = [255,0,0];
        let b = [0,131,0];
        let mut gray = [0;2];
        crate::luma(&[a,b].concat(),&mut gray);
        assert_eq!(gray[0],gray[1]);
        let scopes = [Region{x:0,y:0,w:1,h:1}];
        assert_eq!(changed_scopes(1,1,Rgb24,Some(&a),&b,&scopes).unwrap(),[0]);
    }
    #[test]
    fn move_without_tile_recomputation() {
        let mut p = Perception::new(2,2,vec![255,255,255,255,255,255,0,0,0,0,0,0]).unwrap();
        let before = p.image().unwrap().1.to_vec();
        assert!(p.update(1,&[Op::Move{sx:0,sy:0,x:0,y:1,w:2,h:1}]).unwrap().is_empty());
        let scopes = [Region{x:0,y:0,w:2,h:1},Region{x:0,y:1,w:2,h:1}];
        assert_eq!(changed_scopes(2,2,Gray8,Some(&before),p.image().unwrap().1,&scopes).unwrap(),[1]);
    }
    #[test]
    fn reject_invalid_inputs() {
        let a = Region{x:0,y:0,w:1,h:1};
        for r in [Region{x:usize::MAX,..a},Region{h:usize::MAX,..a},Region{w:0,..a}] {
            assert!(changed_scopes(1,1,Gray8,None,&[0],&[a,r]).is_err());
        }
        assert!(changed_scopes(1,1,Gray8,None,&[0],&[]).is_err());
        assert!(changed_scopes(1,1,Gray8,Some(&[]),&[0],&[a]).is_err());
        assert!(changed_scopes(usize::MAX,2,Rgb24,None,&[0],&[a]).is_err());
    }
}
