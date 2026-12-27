//! Waits for the machine's other server among whoever calls.

use std::io;
use std::net::{SocketAddr, TcpListener};
use std::sync::mpsc;
use std::thread;
use std::time::Duration;

use crate::secure::{Channel, Key};

/// How many are heard at once. Each has only the time of one handshake.
const MOST_HEARD: usize = 16;
const LOOK_EVERY: Duration = Duration::from_millis(2);

impl Channel {
    /// Waits for the server that has the key of `machine`. Others are told to
    /// `refused`, and do not hold it up: several callers are heard at once.
    pub fn accept(
        listener: &TcpListener,
        key: &Key,
        machine: &str,
        mut refused: impl FnMut(SocketAddr, io::Error),
    ) -> io::Result<Self> {
        let (tell, told) = mpsc::channel();
        let mut heard = 0;
        listener.set_nonblocking(true)?;
        loop {
            for (from, answered) in told.try_iter() {
                heard -= 1;
                match answered {
                    Ok(channel) => return Ok(channel),
                    Err(why) => refused(from, why),
                }
            }
            if heard == MOST_HEARD {
                thread::sleep(LOOK_EVERY);
                continue;
            }
            match listener.accept() {
                Ok((stream, from)) => {
                    // Some systems hand the listener's mode on.
                    stream.set_nonblocking(false)?;
                    heard += 1;
                    let (tell, key, machine) = (tell.clone(), key.clone(), machine.to_owned());
                    // Once the right one is found, nobody hears of the others.
                    thread::spawn(move || drop(tell.send((from, Self::answer(stream, &key, &machine)))));
                }
                Err(error) if error.kind() == io::ErrorKind::WouldBlock => thread::sleep(LOOK_EVERY),
                Err(error) => return Err(error),
            }
        }
    }
}
