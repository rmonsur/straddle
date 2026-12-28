//! The two threads at the connection to the other server.

use std::io::{self, Write};
use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::time::Duration;

use crate::ending::Broken;
use crate::engine::{failed, lock, Engine, Memory};
use crate::protocol::Event;
use crate::secure::{Reader, Writer};
use crate::wire::{self, Frame};

/// A server with nothing to say says that it is there this often. One that
/// lost its power or its network closes no connection.
const ALIVE_EVERY: Duration = Duration::from_millis(500);

fn lost(error: io::Error) -> Broken {
    match error.kind() {
        io::ErrorKind::WouldBlock | io::ErrorKind::TimedOut => Broken("the other server has fallen silent".into()),
        _ => failed(error),
    }
}

impl<M: Memory> Engine<M> {
    pub(crate) fn transmit(&self, frames: &Receiver<Frame>, mut to: Writer) -> Result<(), Broken> {
        loop {
            let first = match frames.recv_timeout(ALIVE_EVERY) {
                Ok(frame) => frame,
                Err(RecvTimeoutError::Timeout) => {
                    // One that can no longer share is as good as gone.
                    self.check()?;
                    Frame::Alive
                }
                Err(RecvTimeoutError::Disconnected) => return Ok(()),
            };
            let mut bye = false;
            for frame in std::iter::once(first).chain(frames.try_iter()) {
                wire::write(&mut to, &frame).map_err(failed)?;
                bye |= frame == Frame::Bye;
            }
            to.flush().map_err(failed)?;
            if bye {
                self.ending.said_bye();
            }
        }
    }

    pub(crate) fn receive(&self, mut from: Reader) -> Result<(), Broken> {
        loop {
            let frame = wire::read(&mut from).map_err(lost)?;
            self.settled();
            match frame {
                Frame::Hello(_) => return Err(Broken("a second hello".into())),
                Frame::Bye => self.ending.peer_said_bye(),
                Frame::Alive => {}
                // Handled by who waits for them: were it done here, one that
                // touches a missing page would wait for this very thread.
                Frame::Aside(aside) => self.asides.send(aside).map_err(|_| Broken("nobody hears asides".into()))?,
                Frame::Answer(answer) => self.asking.heard(answer)?,
                Frame::Page { page, message, bytes } => {
                    if page >= self.layout.pages {
                        return Err(Broken("a page the machine does not have".into()));
                    }
                    if bytes.is_some() {
                        self.counters.page_received();
                    }
                    let mut slot = lock(&self.slots[page as usize].0);
                    self.apply(page, &mut slot, Event::Received(message), bytes)?;
                }
            }
        }
    }
}
