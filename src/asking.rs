//! Asks the other server a question and waits for its answer.

use std::sync::{Condvar, Mutex};

use crate::aside::{Aside, Question};
use crate::ending::Broken;
use crate::engine::{lock, Engine, Memory, LOOK_EVERY};
use crate::wire::Frame;

#[derive(Default)]
enum Open {
    #[default]
    Nothing,
    Asked,
    Answered(u64),
}

/// One question is open at a time, so an answer need not say to which it is.
#[derive(Default)]
pub(crate) struct Asking {
    turn: Mutex<()>,
    open: Mutex<Open>,
    answered: Condvar,
}

impl Asking {
    pub(crate) fn heard(&self, answer: u64) -> Result<(), Broken> {
        let mut open = lock(&self.open);
        match *open {
            Open::Asked => *open = Open::Answered(answer),
            Open::Nothing | Open::Answered(_) => return Err(Broken("an answer nobody asked for".into())),
        }
        self.answered.notify_all();
        Ok(())
    }
}

impl<M: Memory> Engine<M> {
    /// Returns the other server's answer, or why none can come any more.
    /// Whoever asks meanwhile waits for its turn.
    pub fn ask(&self, question: Question) -> Result<u64, Broken> {
        let _turn = lock(&self.asking.turn);
        self.check()?;
        *lock(&self.asking.open) = Open::Asked;
        self.tell(Aside::Ask(question))?;
        let mut open = lock(&self.asking.open);
        loop {
            if let Open::Answered(answer) = *open {
                *open = Open::Nothing;
                return Ok(answer);
            }
            self.check()?;
            open = self.asking.answered.wait_timeout(open, LOOK_EVERY).expect("no thread died with the lock").0;
        }
    }

    /// Answers the question that `next_aside` gave last.
    pub fn answer(&self, answer: u64) -> Result<(), Broken> {
        self.send(Frame::Answer(answer))
    }
}
