//! What a server has done so far, for its logs and the tests.

use std::sync::atomic::{AtomicU64, Ordering};

#[derive(Default)]
pub(crate) struct Counters {
    faults: AtomicU64,
    sent: AtomicU64,
    received: AtomicU64,
}

#[derive(Debug, Clone, Copy)]
pub struct Counts {
    pub faults: u64,
    pub pages_sent: u64,
    pub pages_received: u64,
}

impl Counters {
    pub fn fault(&self) {
        self.faults.fetch_add(1, Ordering::Relaxed);
    }

    pub fn page_sent(&self) {
        self.sent.fetch_add(1, Ordering::Relaxed);
    }

    pub fn page_received(&self) {
        self.received.fetch_add(1, Ordering::Relaxed);
    }

    pub fn read(&self) -> Counts {
        Counts {
            faults: self.faults.load(Ordering::Relaxed),
            pages_sent: self.sent.load(Ordering::Relaxed),
            pages_received: self.received.load(Ordering::Relaxed),
        }
    }
}
