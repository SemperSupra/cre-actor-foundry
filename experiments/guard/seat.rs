//! Trusted local producers only. Single seat, no transport, credentials or input events.
use std::sync::Mutex;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Producer { Human, Automation(u64), Agent(u64) }
#[derive(Default)]
struct State { generation: u64, owner: Option<Producer>, stopped: bool }
#[derive(Default)]
pub struct Seat(Mutex<State>);
impl Seat {
    pub fn claim(&self, who: Producer) -> Option<u64> {
        let mut s = self.0.lock().unwrap();
        if s.stopped || (s.owner.is_some() && who != Producer::Human) { return None; }
        s.generation = s.generation.checked_add(1)?;
        s.owner = Some(who);
        Some(s.generation)
    }
    pub fn accepts(&self, who: Producer, ticket: u64) -> bool {
        let s = self.0.lock().unwrap();
        !s.stopped && s.owner == Some(who) && s.generation == ticket
    }
    pub fn revoke(&self) { self.0.lock().unwrap().owner = None; }
    pub fn stop(&self) {
        let mut s = self.0.lock().unwrap();
        s.stopped = true;
        s.owner = None;
    }
    pub fn stopped(&self) -> bool { self.0.lock().unwrap().stopped }
}
#[cfg(test)]
mod tests {
    use super::{Seat, Producer::*};
    #[test]
    fn preemption() {
        let seat = Seat::default();
        assert!(!seat.accepts(Human,0));
        let a = seat.claim(Agent(1)).unwrap();
        assert!(!seat.accepts(Agent(2),a));
        assert!(seat.claim(Automation(2)).is_none());
        let h = seat.claim(Human).unwrap();
        assert!(!seat.accepts(Agent(1),a));
        assert!(seat.accepts(Human,h));
        seat.revoke();
        assert!(!seat.accepts(Human,h));
        assert_ne!(seat.claim(Agent(1)),Some(a));
        seat.stop();
        assert!(seat.stopped() && seat.claim(Human).is_none());
    }
    #[test]
    fn concurrent() {
        for _ in 0..64 {
            let seat = Seat::default();
            let ready = std::sync::Barrier::new(3);
            std::thread::scope(|s| {
                let one = s.spawn(|| { ready.wait(); seat.claim(Agent(1)) });
                let two = s.spawn(|| { ready.wait(); seat.claim(Automation(2)) });
                ready.wait();
                let a = one.join().unwrap();
                let b = two.join().unwrap();
                assert_ne!(a.is_some(),b.is_some());
                let h = seat.claim(Human).unwrap();
                assert!(seat.accepts(Human,h));
                assert!(!seat.accepts(Agent(1),a.unwrap_or(0)));
                assert!(!seat.accepts(Automation(2),b.unwrap_or(0)));
            });
        }
    }
}
