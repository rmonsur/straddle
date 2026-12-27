//! Keeps the pages borrowed from the other server under a limit, so that the
//! memory of the two adds up instead of being held twice.

use std::collections::VecDeque;
use std::sync::{Condvar, Mutex};
use std::thread;
use std::time::Duration;

use crate::ending::Broken;
use crate::engine::{lock, Engine, Memory};
use crate::protocol::Event;

/// How long to wait before looking again at pages that were all in use.
const IN_USE: Duration = Duration::from_micros(200);

/// The borrowed pages, oldest first. Some may have gone back since.
#[derive(Default)]
pub struct Cache {
    queue: Mutex<VecDeque<u64>>,
    grown: Condvar,
}

impl Cache {
    pub fn push(&self, page: u64) {
        lock(&self.queue).push_back(page);
        self.grown.notify_all();
    }

    pub fn len(&self) -> usize {
        lock(&self.queue).len()
    }

    fn oldest_over(&self, most: usize) -> u64 {
        let mut queue = self
            .grown
            .wait_while(lock(&self.queue), |queue| queue.len() <= most)
            .expect("no thread died with the lock");
        queue.pop_front().expect("more pages than none")
    }
}

impl<M: Memory> Engine<M> {
    /// The most pages this server may be holding of the other's.
    pub fn borrowed(&self) -> usize {
        self.cache.len()
    }

    /// Gives the oldest borrowed pages back whenever there are more than
    /// `most`. Returns only on failure, which ends the sharing.
    pub fn keep_under(&self, most: usize) -> Broken {
        loop {
            let page = self.cache.oldest_over(most);
            let mut slot = lock(&self.slots[page as usize].0);
            slot.queued = false;
            if let Err(broken) = self.apply(page, &mut slot, Event::Evict, None) {
                return broken;
            }
            if slot.borrowed() {
                slot.queued = true;
                drop(slot);
                self.cache.push(page);
                thread::sleep(IN_USE);
            }
        }
    }
}
