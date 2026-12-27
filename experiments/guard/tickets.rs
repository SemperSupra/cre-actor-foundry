use std::sync::atomic::{AtomicU64, Ordering::SeqCst};

// Even generations are closed. Tickets never become valid again after revocation.
pub struct Gate(AtomicU64);
impl Gate {
    pub const fn new() -> Self { Self(AtomicU64::new(0)) }
    pub fn arm(&self) -> Option<u64> {
        let n = self.0.load(SeqCst);
        if n & 1 != 0 || n >= u64::MAX - 1 { return None; }
        self.0.compare_exchange(n, n+1, SeqCst, SeqCst).ok().map(|_| n+1)
    }
    pub fn revoke(&self) {
        let _ = self.0.fetch_update(SeqCst, SeqCst, |n| Some((n | 1).saturating_add(1)));
    }
    pub fn accepts(&self, ticket: u64) -> bool {
        ticket & 1 == 1 && self.0.load(SeqCst) == ticket
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn delayed_ui_and_pending_motion() {
        let g = Gate::new();
        let ticket = g.arm().unwrap();
        let pending = [ticket; 4];
        let mut writes = 0;
        for t in pending {
            if g.accepts(t) {
                writes += 1;
                g.revoke(); // failed write before UI notification
            }
        }
        assert_eq!(writes,1);
        assert!(!g.accepts(ticket));
        assert!(g.arm().is_some());
        assert!(!g.accepts(ticket));
    }
    #[test]
    fn loss_during_connect() {
        let g = Gate::new();
        for _ in 0..128 {
            let t = g.arm().unwrap();
            assert!(g.accepts(t));
            assert!(g.arm().is_none());
            std::thread::scope(|s| { s.spawn(|| g.revoke()); });
            assert!(!g.accepts(t));
        }
    }
}
