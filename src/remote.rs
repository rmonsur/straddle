//! A page on the server that is not its home.

use crate::protocol::{Access, Action, Event, Message, Step, Violation, Want};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct RemotePage {
    pub local: Access,
    want: Option<Want>,
    /// What was asked of the home and not answered yet.
    requested: Option<Want>,
    /// A recall that waits for the hold to end.
    recall: Option<Access>,
    held: bool,
}

impl Default for RemotePage {
    fn default() -> Self {
        Self { local: Access::Invalid, want: None, requested: None, recall: None, held: false }
    }
}

impl RemotePage {
    pub fn held(&self) -> bool {
        self.held
    }

    pub fn step(self, event: Event) -> Step<Self> {
        match event {
            Event::Fault(want) => Ok(self.fault(want)),
            Event::HoldOver => {
                let page = Self { held: false, recall: None, ..self };
                Ok(match self.recall {
                    Some(keep) => page.give_back(keep),
                    None => (page, Vec::new()),
                })
            }
            Event::Evict => Ok(self.evict()),
            Event::Received(Message::Grant { want, data }) => self.granted(want, data),
            Event::Received(Message::Recall(keep)) => self.recalled(keep),
            Event::Received(_) => Err(Violation("a message only a remote sends reached a remote")),
        }
    }

    fn fault(self, want: Want) -> (Self, Vec<Action>) {
        if self.local.allows(want) {
            return (self, vec![Action::Wake]);
        }
        Self { want: self.want.max(Some(want)), ..self }.ask(Vec::new())
    }

    fn ask(self, mut actions: Vec<Action>) -> (Self, Vec<Action>) {
        match (self.want, self.requested) {
            (Some(want), None) => {
                actions.push(Action::Send(Message::Request(want)));
                (Self { requested: Some(want), ..self }, actions)
            }
            _ => (self, actions),
        }
    }

    fn granted(self, want: Want, data: bool) -> Step<Self> {
        if self.requested != Some(want) {
            return Err(Violation("a grant of something not asked for"));
        }
        if data != (self.local == Access::Invalid) {
            return Err(Violation("a grant with bytes that were not due, or without"));
        }
        let mut actions = vec![match data {
            true => Action::Install(want.access()),
            false => Action::Unprotect,
        }];
        actions.push(Action::Wake);
        if !self.held {
            actions.push(Action::StartHold);
        }
        let still = self.want.filter(|&wanted| !want.access().allows(wanted));
        let page = Self { local: want.access(), want: still, requested: None, held: true, ..self };
        Ok(page.ask(actions))
    }

    fn recalled(self, keep: Access) -> Step<Self> {
        if self.recall.is_some() {
            return Err(Violation("a second recall before the first was answered"));
        }
        if keep == Access::Exclusive {
            return Err(Violation("a recall that takes nothing"));
        }
        if self.held && self.local > keep {
            return Ok((Self { recall: Some(keep), ..self }, Vec::new()));
        }
        Ok(self.give_back(keep))
    }

    fn give_back(self, keep: Access) -> (Self, Vec<Action>) {
        let data = self.local == Access::Exclusive;
        let kept = self.local.min(keep);
        let mut actions = Vec::new();
        if data {
            actions.push(Action::Protect);
        }
        actions.push(Action::Send(Message::Recalled { kept, data }));
        if kept == Access::Invalid && self.local != Access::Invalid {
            actions.push(Action::Drop);
        }
        (Self { local: kept, ..self }, actions)
    }

    fn evict(self) -> (Self, Vec<Action>) {
        let busy = self.held || self.recall.is_some() || self.requested.is_some();
        if busy || self.local == Access::Invalid {
            return (self, Vec::new());
        }
        let data = self.local == Access::Exclusive;
        let mut actions = Vec::new();
        if data {
            actions.push(Action::Protect);
        }
        actions.push(Action::Send(Message::Evicted { data }));
        actions.push(Action::Drop);
        (Self { local: Access::Invalid, ..self }, actions)
    }
}
