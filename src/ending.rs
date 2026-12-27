//! How sharing ends: both servers say goodbye, or it breaks.

use std::fmt;
use std::sync::{Condvar, Mutex, MutexGuard};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Broken(pub String);

impl fmt::Display for Broken {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "the servers can no longer share the machine's memory: {}", self.0)
    }
}

impl std::error::Error for Broken {}

/// Why a server need not go on.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Over {
    /// The other server said goodbye: its part of the machine has ended.
    PeerLeft,
    Broken(Broken),
}

#[derive(Default)]
struct State {
    /// This server's goodbye has left it: before that it must not exit.
    said_bye: bool,
    peer_said_bye: bool,
    broken: Option<Broken>,
}

impl State {
    fn both_said_bye(&self) -> bool {
        self.said_bye && self.peer_said_bye
    }
}

#[derive(Default)]
pub struct Ending {
    state: Mutex<State>,
    changed: Condvar,
}

impl Ending {
    fn state(&self) -> MutexGuard<'_, State> {
        self.state.lock().expect("no thread died with the lock")
    }

    pub fn said_bye(&self) {
        self.state().said_bye = true;
        self.changed.notify_all();
    }

    pub fn peer_said_bye(&self) {
        self.state().peer_said_bye = true;
        self.changed.notify_all();
    }

    /// Keeps the first failure only.
    pub fn broke(&self, broken: Broken) {
        self.state().broken.get_or_insert(broken);
        self.changed.notify_all();
    }

    pub fn check(&self) -> Result<(), Broken> {
        self.state().broken.clone().map_or(Ok(()), Err)
    }

    /// Whether either server has said goodbye: then the connection may close.
    pub fn left(&self) -> bool {
        let state = self.state();
        state.said_bye || state.peer_said_bye
    }

    /// Whether this server has said goodbye.
    pub fn left_by_us(&self) -> bool {
        self.state().said_bye
    }

    /// Returns once sharing has broken, and never if it ends well.
    pub fn until_broken(&self) -> Broken {
        let mut state = self.state();
        loop {
            match &state.broken {
                Some(broken) if !state.both_said_bye() => return broken.clone(),
                _ => state = self.changed.wait(state).expect("no thread died with the lock"),
            }
        }
    }

    pub fn until_over(&self) -> Over {
        let state = self
            .changed
            .wait_while(self.state(), |state| !state.peer_said_bye && state.broken.is_none())
            .expect("no thread died with the lock");
        match &state.broken {
            Some(broken) if !state.peer_said_bye => Over::Broken(broken.clone()),
            _ => Over::PeerLeft,
        }
    }

    pub fn wait(&self) -> Result<(), Broken> {
        let state = self
            .changed
            .wait_while(self.state(), |state| !state.both_said_bye() && state.broken.is_none())
            .expect("no thread died with the lock");
        match &state.broken {
            Some(broken) if !state.both_said_bye() => Err(broken.clone()),
            _ => Ok(()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn broken() -> Broken {
        Broken("a cable".into())
    }

    #[test]
    fn a_goodbye_is_no_failure_whatever_breaks_after_it() {
        let ending = Ending::default();
        ending.peer_said_bye();
        ending.broke(broken());
        assert_eq!(ending.until_over(), Over::PeerLeft);
        assert!(ending.left() && !ending.left_by_us());
    }

    #[test]
    fn a_failure_before_any_goodbye_is_told_and_the_first_one_stays() {
        let ending = Ending::default();
        ending.broke(broken());
        ending.broke(Broken("another".into()));
        ending.said_bye();
        assert_eq!(ending.until_over(), Over::Broken(broken()));
        assert_eq!((ending.check(), ending.wait()), (Err(broken()), Err(broken())));
        assert!(ending.left_by_us());
    }

    #[test]
    fn two_goodbyes_end_it_well() {
        let ending = Ending::default();
        ending.said_bye();
        ending.peer_said_bye();
        ending.broke(broken());
        assert_eq!(ending.wait(), Ok(()));
    }
}
