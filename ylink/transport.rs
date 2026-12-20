//! YLink transport policies. No socket, credentials or wire format live here.
use std::collections::VecDeque;
use std::time::{Duration, Instant};

/// A native video window shared across displays on one reliable, ordered stream.
/// Only the video branch of the select loop is paused. Input, heartbeats, close,
/// switch and receipt handling must remain live when all credits are in use.
#[derive(Default)]
pub(crate) struct FrameWindow {
    enabled: bool,
    in_flight: VecDeque<Instant>,
    limit: usize,
    floor_ms: Option<u32>,
    floor_at: Option<Instant>,
    last_pressure: Option<Instant>,
}

impl FrameWindow {
    pub fn start(&mut self, enabled: bool) {
        *self = Self { enabled, limit: 2, ..Self::default() };
    }

    pub fn active(&self) -> bool { self.enabled }

    pub fn ready(&self) -> bool {
        !self.enabled || self.in_flight.len() < self.limit
    }

    pub fn sent(&mut self, now: Instant) {
        if self.enabled {
            self.in_flight.push_back(now);
        }
    }

    pub fn received(&mut self, now: Instant, backlog: u32, fps: u32) -> bool {
        let Some(sent) = self.in_flight.pop_front() else { return false; };
        let ms = now.saturating_duration_since(sent).as_millis().min(3000) as u32;
        let estimate = self.floor_ms.unwrap_or(ms);
        if ms < estimate || self.floor_at.map_or(true, |ts|
            now.saturating_duration_since(ts) >= Duration::from_secs(20)) {
            self.floor_ms = Some(ms);
            self.floor_at = Some(now);
        }
        // Don't train the window upwards on queuing delay. A cool-down prevents
        // one lucky frame from re-opening it during a burst.
        let floor = self.floor_ms.unwrap_or(ms);
        if backlog > 1 || ms > floor + 95 || ms > 360 {
            self.last_pressure = Some(now);
            self.limit = 1;
        } else if self.last_pressure.map_or(true, |ts|
            now.saturating_duration_since(ts) >= Duration::from_millis(420)) {
            let target = ((floor * fps.clamp(15, 120) + 999) / 1000 + 1).clamp(2, 6);
            self.limit = (self.limit + 1).min(target as usize);
        }
        true
    }

    pub fn tick(&mut self, now: Instant) {
        // A peer advertising support but never acknowledging must not block
        // other viewers or leave a display locked. Keep its legacy QoS active.
        if let Some(t) = self.in_flight.front() {
            if now.saturating_duration_since(*t) >= Duration::from_secs(2) {
                self.start(false);
            }
        }
    }
}

/// Preserve every decode and recording operation. Coalesce only presentation
/// while there are newer frames waiting; idle and final frames always render.
pub(crate) fn present(last: Option<Instant>, now: Instant, queued: usize) -> bool {
    queued <= 1 || last.map_or(true, |t|
        now.saturating_duration_since(t) >= Duration::from_millis(40))
}

/// Only adjacent plain hover events already pending in the queue may merge.
/// Mouse mask bits 0..2 are the event kind. Bit 3 and up carry buttons.
/// Track holds separately since a drag can send move events with a zero mask.
#[derive(Default)]
pub(crate) struct Hover {
    held: u32,
}
impl Hover {
    fn observe(&mut self, event: Option<(i32, bool)>) -> bool {
        let Some((mask, modified)) = event else { return false; };
        let buttons = (mask as u32) >> 3;
        match mask & 7 {
            1 => self.held |= buttons,
            2 => self.held &= !buttons,
            _ => {}
        }
        self.held == 0 && mask == 0 && !modified
    }

    pub fn drain<T>(
        &mut self,
        mut current: T,
        mut next: impl FnMut() -> Option<T>,
        mouse: impl Fn(&T) -> Option<(i32, bool)>,
    ) -> (T, Option<T>) {
        if self.observe(mouse(&current)) {
            for _ in 0..15 {
                let Some(candidate) = next() else { break; };
                if !self.observe(mouse(&candidate)) {
                    return (current, Some(candidate));
                }
                current = candidate;
            }
        }
        (current, None)
    }
}

/// Use only when a trusted relay exists and the direct TCP attempt is eligible.
pub(crate) fn punch_budget(original_ms: u64, signal_ms: u64, failed: bool) -> u64 {
    let base = if failed { 1100 } else { 1800 };
    original_ms.min(signal_ms.saturating_mul(4).saturating_add(600).clamp(base, 3200))
}

/// Small differences in the two local-to-relay paths are not meaningful.
pub(crate) fn best_relay(a: Option<u32>, b: Option<u32>, last: Option<usize>) -> Option<usize> {
    match (a, b) {
        (None, None) => None,
        (Some(_), None) => Some(0),
        (None, Some(_)) => Some(1),
        (Some(a), Some(b)) => {
            if a.abs_diff(b) < 15 {
                if let Some(old @ 0..=1) = last {
                    return Some(old);
                }
            }
            Some(usize::from(b < a))
        }
    }
}

/// Retry on the same signalling connection; keep the final long recovery
/// window, the original retry count and the deadlines of unrelated servers.
pub(crate) fn signal_wait(attempt: u64, eligible: bool) -> u64 {
    match (eligible, attempt) {
        (true, 1) => 1200,
        (true, 2) => 2400,
        _ => attempt.saturating_mul(3000),
    }
}
