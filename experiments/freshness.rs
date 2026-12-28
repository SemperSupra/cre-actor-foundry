//! Offline display freshness monitor. All caller timestamps share one monotonic origin.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum State { Waiting, Current, Updating, Delayed, Stale, Invalid, Closed }
#[derive(Clone, Copy, Debug)]
pub enum Event { Tick, Heartbeat(u64), Presented(u64), Close }
pub struct Monitor {
    warn: u64,
    expire: u64,
    time: u64,
    confirmed: u64,
    wanted: Option<u64>,
    shown: Option<u64>,
    pending: Option<u64>,
    state: State,
}
impl Monitor {
    pub fn new(start: u64, warn: u64, expire: u64) -> Option<Self> {
        if warn == 0 || warn >= expire { return None; }
        Some(Self { warn, expire, time:start, confirmed:start, wanted:None,
            shown:None, pending:None, state:State::Waiting })
    }
    pub fn step(&mut self, now:u64, event:Event) -> State {
        use State::*;
        if matches!(self.state, Closed|Invalid) { return self.state; }
        if now < self.time { self.state=Invalid; return self.state; }
        self.time=now;
        if matches!(event,Event::Close) { self.state=Closed; return self.state; }
        // A late response cannot clear an expired monitor. Start a fresh observation.
        if self.state==Stale || now-self.confirmed >= self.expire ||
            self.pending.is_some_and(|t| now-t >= self.expire) {
            self.state=Stale; return self.state;
        }
        match event {
            Event::Heartbeat(id) => {
                if id==0 || self.wanted.is_some_and(|n| id<n) {
                    self.state=Invalid; return self.state;
                }
                self.confirmed=now;
                self.wanted=Some(id);
                if self.shown!=self.wanted { self.pending.get_or_insert(now); }
            }
            Event::Presented(id) => {
                if self.wanted.is_none_or(|n| id>n) || id==0 || self.shown.is_some_and(|n| id<n) {
                    self.state=Invalid; return self.state;
                }
                self.shown=Some(id);
                if self.shown==self.wanted { self.pending=None; }
            }
            _ => {}
        }
        self.state=if now-self.confirmed >= self.warn || self.pending.is_some_and(|t| now-t>=self.warn) {
            Delayed
        } else if self.shown.is_none() { Waiting }
        else if self.pending.is_some() { Updating }
        else { Current };
        self.state
    }
}
#[cfg(test)]
mod tests {
    use super::{Monitor,Event::*,State::*};
    fn active()->Monitor {
        let mut m=Monitor::new(0,30,100).unwrap();
        assert_eq!(m.step(0,Heartbeat(1)),Waiting);
        assert_eq!(m.step(0,Presented(1)),Current);
        m
    }
    #[test] fn idle_display() {
        let mut m=active();
        for n in 1..1001 { assert_eq!(m.step(n*20,Heartbeat(1)),Current); }
    }
    #[test] fn no_refresh_from_repaint() {
        let mut m=active();
        assert_eq!(m.step(29,Tick),Current);
        assert_eq!(m.step(30,Presented(1)),Delayed);
        assert_eq!(m.step(100,Heartbeat(1)),Stale);
        assert_eq!(m.step(101,Presented(1)),Stale);
    }
    #[test] fn continuous_changes_cannot_hide_stall() {
        let mut m=active();
        assert_eq!(m.step(5,Heartbeat(2)),Updating);
        assert_eq!(m.step(35,Heartbeat(3)),Delayed);
        assert_eq!(m.step(80,Presented(2)),Delayed);
        assert_eq!(m.step(105,Presented(3)),Stale);
    }
    #[test] fn latest_only() {
        let mut m=active();
        m.step(5,Heartbeat(2)); m.step(10,Heartbeat(3));
        assert_eq!(m.step(11,Presented(3)),Current);
        assert_eq!(m.step(12,Presented(2)),Invalid);
    }
    #[test] fn stop() {
        let mut m=active();
        assert_eq!(m.step(1,Close),Closed);
        assert_eq!(m.step(2,Heartbeat(1)),Closed);
    }
    #[test] fn bad_evidence() {
        assert!(Monitor::new(0,5,5).is_none());
        assert!(Monitor::new(0,0,1).is_none());
        for e in [Presented(2),Heartbeat(0),Presented(0)] {
            assert_eq!(active().step(2,e),Invalid);
        }
        let mut m=active(); m.step(2,Tick);
        assert_eq!(m.step(1,Tick),Invalid);
    }
    #[test] fn boundaries() {
        for ttl in 2..100u64 {
            for age in 0..=ttl+1 {
                let mut m=Monitor::new(10,ttl/2,ttl).unwrap();
                let expected=if age>=ttl {Stale} else if age>=ttl/2 {Delayed} else {Waiting};
                assert_eq!(m.step(10+age,Tick),expected);
            }
        }
    }
}
