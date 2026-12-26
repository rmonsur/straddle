//! A page on its home server, which orders every change to it.

use crate::protocol::{Access, Action, Event, Message, Step, Violation, Want};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct HomePage {
    pub local: Access,
    /// What the remote has, as far as the messages so far say.
    pub remote: Access,
    recalling: bool,
    held: bool,
    local_want: Option<Want>,
    remote_want: Option<Want>,
}

impl Default for HomePage {
    fn default() -> Self {
        Self {
            local: Access::Exclusive,
            remote: Access::Invalid,
            recalling: false,
            held: false,
            local_want: None,
            remote_want: None,
        }
    }
}

impl HomePage {
    pub fn held(&self) -> bool {
        self.held
    }

    pub fn step(self, event: Event) -> Step<Self> {
        match event {
            Event::Fault(want) => Ok(self.fault(want)),
            Event::HoldOver => Ok(Self { held: false, ..self }.advance(Vec::new())),
            // The home copy is the page's backing: it leaves only by a grant.
            Event::Evict => Ok((self, Vec::new())),
            Event::Received(message) => self.received(message),
        }
    }

    fn fault(self, want: Want) -> (Self, Vec<Action>) {
        if self.local.allows(want) {
            return (self, vec![Action::Wake]);
        }
        Self { local_want: self.local_want.max(Some(want)), ..self }.advance(Vec::new())
    }

    fn received(self, message: Message) -> Step<Self> {
        match message {
            Message::Request(want) => {
                if self.remote_want.is_some() {
                    return Err(Violation("a second request before the first was answered"));
                }
                if self.remote.allows(want) {
                    return Err(Violation("a request for access the remote has"));
                }
                Ok(Self { remote_want: Some(want), ..self }.advance(Vec::new()))
            }
            Message::Recalled { kept, data } => {
                if !self.recalling {
                    return Err(Violation("an answer to no recall"));
                }
                Self { recalling: false, ..self }.returned(kept, data)
            }
            Message::Evicted { data } => self.returned(Access::Invalid, data),
            Message::Grant { .. } | Message::Recall(_) => Err(Violation("a message only a home sends reached a home")),
        }
    }

    /// The remote now has `kept`, and sent its bytes if it had written them.
    fn returned(self, kept: Access, data: bool) -> Step<Self> {
        if data != (self.local == Access::Invalid) {
            return Err(Violation("bytes came back that were not due, or did not"));
        }
        if kept > self.remote || kept == Access::Exclusive {
            return Err(Violation("the remote kept more than it may"));
        }
        let next = Self { remote: kept, ..self };
        if !data {
            return Ok(next.advance(Vec::new()));
        }
        let local = match kept {
            Access::Invalid => Access::Exclusive,
            _ => Access::Shared,
        };
        Ok(Self { local, ..next }.advance(vec![Action::Install(local)]))
    }

    fn advance(self, actions: Vec<Action>) -> (Self, Vec<Action>) {
        let (page, actions) = self.serve_local(actions);
        if page.recalling {
            return (page, actions);
        }
        match (page.local_want, page.remote_want) {
            (Some(want), _) => page.recall(want, actions),
            (None, Some(want)) if !page.held => page.grant(want, actions),
            _ => (page, actions),
        }
    }

    fn serve_local(self, mut actions: Vec<Action>) -> (Self, Vec<Action>) {
        let Some(want) = self.local_want else {
            return (self, actions);
        };
        let sole = self.local == Access::Shared && self.remote == Access::Invalid;
        if !self.local.allows(want) && !sole {
            return (self, actions);
        }
        let upgrade = !self.local.allows(want);
        if upgrade {
            actions.push(Action::Unprotect);
        }
        actions.push(Action::Wake);
        if !self.held {
            actions.push(Action::StartHold);
        }
        let local = if upgrade { Access::Exclusive } else { self.local };
        (Self { local, local_want: None, held: true, ..self }, actions)
    }

    fn recall(self, want: Want, mut actions: Vec<Action>) -> (Self, Vec<Action>) {
        let keep = match want {
            Want::Read => Access::Shared,
            Want::Write => Access::Invalid,
        };
        actions.push(Action::Send(Message::Recall(keep)));
        (Self { recalling: true, ..self }, actions)
    }

    fn grant(self, want: Want, mut actions: Vec<Action>) -> (Self, Vec<Action>) {
        if self.local == Access::Exclusive {
            actions.push(Action::Protect);
        }
        let data = self.remote == Access::Invalid;
        actions.push(Action::Send(Message::Grant { want, data }));
        let local = match want {
            Want::Read => Access::Shared,
            Want::Write => {
                actions.push(Action::Drop);
                Access::Invalid
            }
        };
        (Self { local, remote: want.access(), remote_want: None, ..self }, actions)
    }
}
