use std::sync::{Arc, Weak};
use crate::seat::{Seat, Producer};
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Permit { pub who: Producer, pub ticket:u64 }
impl Permit {
    pub fn claim(seat:&Seat, who:Producer)->Option<Self>{
        seat.claim(who).map(|ticket| Self{who,ticket})
    }
    pub fn valid(self,seat:&Seat)->bool{seat.accepts(self.who,self.ticket)}
}
pub struct Port { seat:Weak<Seat>, permit:Permit, sequence:u64 }
impl Port {
    pub fn open(seat:&Arc<Seat>, who:Producer)->Option<Self>{
        if !matches!(who,Producer::Automation(1..)|Producer::Agent(1..)){return None}
        Some(Self{seat:Arc::downgrade(seat),permit:Permit::claim(seat,who)?,sequence:0})
    }
    pub fn admit(&mut self,seat:&Arc<Seat>,sequence:u64)->Option<Permit>{
        if !Arc::ptr_eq(&self.seat.upgrade()?,seat)||!self.permit.valid(seat)||self.sequence.checked_add(1)!=Some(sequence){return None}
        self.sequence=sequence;
        Some(self.permit)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn producers(){
        for who in [Producer::Automation(1),Producer::Agent(2)]{
            let s=Arc::new(Seat::default());
            let mut p=Port::open(&s,who).unwrap();
            assert!(Port::open(&s,Producer::Agent(3)).is_none());
            let other=Arc::new(Seat::default());
            assert!(Port::open(&other,who).is_some());
            assert!(p.admit(&other,1).is_none());
            let first=p.admit(&s,1).unwrap();
            assert!(first.valid(&s));
            assert!(p.admit(&s,1).is_none() && p.admit(&s,3).is_none());
            let pending=p.admit(&s,2).unwrap();
            let human=Permit::claim(&s,Producer::Human).unwrap();
            assert!(!pending.valid(&s)&&human.valid(&s)&&p.admit(&s,3).is_none());
            s.stop();
            assert!(!human.valid(&s));
        }
    }
}
