//! How long a server keeps a page it was just given before it gives it up.
//!
//! A short hold lets one instruction finish. But an instruction can need
//! several pages at once, such as page tables it marks, and each comes from
//! the other server: with short holds alone the first is gone before the last
//! is there, for ever. So a page that keeps going back and forth is now and
//! then kept long enough to collect the others.

use std::time::{Duration, Instant};

const SHORT: Duration = Duration::from_micros(100);
/// Several trips between servers of one zone.
const LONG: Duration = Duration::from_millis(2);
/// One hold in so many is long, which bounds what a contended page pays.
const LONG_EVERY: u32 = 8;
/// A page left alone for this long starts over.
const QUIET: Duration = Duration::from_millis(20);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Hold {
    Short,
    Long,
}

impl Hold {
    pub fn length(self) -> Duration {
        match self {
            Self::Short => SHORT,
            Self::Long => LONG,
        }
    }
}

/// The holds of one page since it was last left alone.
#[derive(Debug, Clone, Copy, Default)]
pub(crate) struct Holds {
    last: Option<Instant>,
    in_a_row: u32,
}

impl Holds {
    pub fn next(self, now: Instant) -> (Self, Hold) {
        let again = self.last.is_some_and(|last| now.saturating_duration_since(last) < QUIET);
        let in_a_row = if again { self.in_a_row.wrapping_add(1) } else { 1 };
        let hold = if in_a_row % LONG_EVERY == 0 { Hold::Long } else { Hold::Short };
        (Self { last: Some(now), in_a_row }, hold)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn holds(apart: Duration, count: u32) -> Vec<Hold> {
        let start = Instant::now();
        let mut page = Holds::default();
        (0..count)
            .map(|number| {
                let (next, hold) = page.next(start + apart * number);
                page = next;
                hold
            })
            .collect()
    }

    #[test]
    fn a_page_that_keeps_coming_back_is_kept_long_now_and_then() {
        let holds = holds(Duration::from_millis(1), 2 * LONG_EVERY);
        let long: Vec<_> = (1..).zip(&holds).filter(|(_, hold)| **hold == Hold::Long).map(|(at, _)| at).collect();
        assert_eq!(long, [LONG_EVERY, 2 * LONG_EVERY]);
    }

    #[test]
    fn a_page_asked_for_now_and_then_is_never_kept_long() {
        assert!(holds(QUIET, 3 * LONG_EVERY).iter().all(|hold| *hold == Hold::Short));
    }
}
