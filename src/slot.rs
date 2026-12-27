//! What a server keeps for each page of the machine.

use crate::hold::Holds;
use crate::home::HomePage;
use crate::protocol::{Access, Event, Step};
use crate::remote::RemotePage;

#[derive(Clone, Copy)]
pub(crate) enum Page {
    Home(HomePage),
    Remote(RemotePage),
}

impl Page {
    pub fn step(self, event: Event) -> Step<Self> {
        match self {
            Self::Home(page) => page.step(event).map(|(page, actions)| (Self::Home(page), actions)),
            Self::Remote(page) => page.step(event).map(|(page, actions)| (Self::Remote(page), actions)),
        }
    }
}

pub(crate) struct Slot {
    pub page: Page,
    /// Counts the times its processors were told to try again.
    pub wakes: u64,
    /// Whether the cache's queue names this page.
    pub queued: bool,
    pub holds: Holds,
}

impl Slot {
    pub fn new(page: Page) -> Self {
        Self { page, wakes: 0, queued: false, holds: Holds::default() }
    }

    pub fn borrowed(&self) -> bool {
        matches!(self.page, Page::Remote(page) if page.local != Access::Invalid)
    }
}
