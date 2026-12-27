"""Apply to pinned upstream only. No endpoint, pixels, key values or titles in metrics."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'crates/ironrdp-agent/src/attach.rs'
s=p.read_text()
def patch(a,b):
    global s
    if s.count(a)!=1: raise ValueError(a)
    s=s.replace(a,b)
patch('let mut frame = Some(','''let mut metrics = SurfaceMetrics::default();
    let mut refresh_interval = options.interval;
    if let Ok(value) = std::env::var("RDP_SURFACE_INTERVAL_MS") {
        let ms = value.parse::<u64>()?;
        anyhow::ensure!((50..=2000).contains(&ms), "interval outside 50..2000");
        refresh_interval = Duration::from_millis(ms);
    }
    let mut frame = Some(''')
s=s.replace('Instant::now() + options.interval','Instant::now() + refresh_interval')
patch('let fetched = match frame.take()', '''let started = Instant::now();
                let cached = frame.is_some();
                let fetched = match frame.take()''')
patch('Ok(frame) => view.draw(&frame)?,','''Ok(frame) => {
                        let fetched_at = Instant::now();
                        view.draw(&frame)?;
                        if !cached {
                            metrics.record((fetched_at - started).as_micros(), fetched_at.elapsed().as_micros());
                        }
                    },''')
s+="""
#[derive(Default)]
struct SurfaceMetrics {
    samples: u64,
    fetch_us: u128,
    draw_us: u128,
    max_us: u128,
}
impl SurfaceMetrics {
    fn record(&mut self, fetch: u128, draw: u128) {
        self.samples += 1;
        self.fetch_us += fetch;
        self.draw_us += draw;
        self.max_us = self.max_us.max(fetch + draw);
    }
}
impl Drop for SurfaceMetrics {
    fn drop(&mut self) {
        if std::env::var("RDP_SURFACE_METRICS").as_deref() == Ok("1") {
            eprintln!("surface_v1 samples={} fetch_total_us={} draw_total_us={} max_cycle_us={}", self.samples,self.fetch_us,self.draw_us,self.max_us);
        }
    }
}
#[test]
fn surface_metrics_test() {
    let mut m=SurfaceMetrics::default();
    m.record(15,9);
    m.record(3,10);
    assert_eq!((m.samples,m.fetch_us,m.draw_us,m.max_us),(2,18,19,24));
}
"""
p.write_text(s)
