//! What both sides of the protocol share.

use std::fmt;

/// What a server may do with its copy of a page.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Access {
    Invalid,
    Shared,
    Exclusive,
}

/// What a processor needs of a page.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Want {
    Read,
    Write,
}

impl Want {
    pub fn access(self) -> Access {
        match self {
            Self::Read => Access::Shared,
            Self::Write => Access::Exclusive,
        }
    }
}

impl Access {
    pub fn allows(self, want: Want) -> bool {
        self >= want.access()
    }
}

/// Messages about one page. They must arrive in the order they were sent.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Message {
    /// Remote to home: a processor needs the page.
    Request(Want),
    /// Home to remote: the page, with its bytes unless the remote has them.
    Grant { want: Want, data: bool },
    /// Home to remote: keep no more than this access.
    Recall(Access),
    /// Remote to home: the recall is done. `data` when the page was written.
    Recalled { kept: Access, data: bool },
    /// Remote to home: the remote gave its copy up by itself.
    Evicted { data: bool },
}

impl Message {
    pub fn carries_page(self) -> bool {
        match self {
            Self::Grant { data, .. } | Self::Recalled { data, .. } | Self::Evicted { data } => data,
            Self::Request(_) | Self::Recall(_) => false,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Event {
    /// A processor of this server faulted on the page.
    Fault(Want),
    Received(Message),
    /// The time this server may keep a page it was just given is over.
    HoldOver,
    /// This server is short of room.
    Evict,
}

/// What to do to this server's memory, in order. What is sent has the bytes the
/// page has at that point, and may arrive before the actions after it are done:
/// `Engine::settled` keeps the other server's answer waiting for them.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Action {
    /// Lay the received bytes in place with this access.
    Install(Access),
    /// Change the access to the copy that is there.
    Protect,
    Unprotect,
    /// Send, with the page's bytes when the message carries them.
    Send(Message),
    Drop,
    /// Let the processors that wait for the page try again.
    Wake,
    StartHold,
}

/// The other side did something the protocol does not allow.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Violation(pub &'static str);

impl fmt::Display for Violation {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "the coherence protocol was broken: {}", self.0)
    }
}

impl std::error::Error for Violation {}

pub type Step<P> = Result<(P, Vec<Action>), Violation>;
