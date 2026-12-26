//! Runs the protocol for every page of a machine, over one TCP connection.

use std::io::{self, BufReader, BufWriter, Write};
use std::net::TcpStream;
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::thread;
use std::time::{Duration, Instant};

use crate::aside::Aside;
use crate::cache::Cache;
use crate::counts::{Counters, Counts};
use crate::ending::{Broken, Ending};
use crate::home::HomePage;
use crate::protocol::{Access, Action, Event, Message, Want};
use crate::remote::RemotePage;
use crate::slot::{Page, Slot};
use crate::wire::{self, Frame, Layout, PageBytes};

/// How long a server keeps a page it was just given before it gives it up.
pub const HOLD: Duration = Duration::from_micros(100);

/// The machine's memory on this server. The engine never calls it for one
/// page from two threads at once.
pub trait Memory: Send + Sync + 'static {
    /// Lays the bytes in place at once, and wakes nobody.
    fn install(&self, page: u64, bytes: Box<PageBytes>, access: Access) -> io::Result<()>;
    /// Must return only once no write to the page is under way.
    fn protect(&self, page: u64) -> io::Result<()>;
    /// Wakes nobody.
    fn unprotect(&self, page: u64) -> io::Result<()>;
    fn read(&self, page: u64) -> io::Result<Box<PageBytes>>;
    fn drop_page(&self, page: u64) -> io::Result<()>;
    /// Lets the processors that stopped at the page try again.
    fn wake(&self, page: u64) -> io::Result<()>;
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Server {
    First,
    Second,
}

pub struct Engine<M> {
    pub memory: M,
    layout: Layout,
    pub(crate) slots: Vec<(Mutex<Slot>, Condvar)>,
    pub(crate) cache: Cache,
    outgoing: Sender<Frame>,
    holds: Sender<(Instant, u64)>,
    ending: Ending,
    counters: Counters,
    asides: Sender<Aside>,
    told: Mutex<Receiver<Aside>>,
}

pub fn at_home(layout: Layout, server: Server, page: u64) -> bool {
    (page < layout.split) == (server == Server::First)
}

pub(crate) fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().expect("no thread died with the lock")
}

fn failed(error: io::Error) -> Broken {
    Broken(error.to_string())
}

impl<M: Memory> Engine<M> {
    /// Agrees on the layout with the other server, then serves its requests.
    pub fn start(memory: M, layout: Layout, server: Server, stream: TcpStream) -> io::Result<Arc<Self>> {
        stream.set_nodelay(true)?;
        let mut from = BufReader::new(stream.try_clone()?);
        let mut to = BufWriter::new(stream);
        wire::write(&mut to, &Frame::Hello(layout))?;
        to.flush()?;
        if wire::read(&mut from)? != Frame::Hello(layout) {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "the servers' layouts differ"));
        }
        let slot = |number| {
            let page = match at_home(layout, server, number) {
                true => Page::Home(HomePage::default()),
                false => Page::Remote(RemotePage::default()),
            };
            (Mutex::new(Slot::new(page)), Condvar::new())
        };
        let (outgoing, frames) = mpsc::channel();
        let (holds, due) = mpsc::channel();
        let (asides, told) = mpsc::channel();
        let engine = Arc::new(Self {
            memory,
            layout,
            slots: (0..layout.pages).map(slot).collect(),
            cache: Cache::default(),
            outgoing,
            holds,
            ending: Ending::default(),
            counters: Counters::default(),
            asides,
            told: Mutex::new(told),
        });
        // Sending has a thread of its own: were the receiver to send, two
        // full connections could leave each server waiting for the other.
        let (sender, receiver, timer) = (engine.clone(), engine.clone(), engine.clone());
        thread::spawn(move || sender.note(sender.transmit(&frames, to)));
        thread::spawn(move || receiver.note(receiver.receive(from)));
        thread::spawn(move || timer.end_holds(&due));
        Ok(engine)
    }

    /// Asks for the access and does not wait: `Memory::wake` tells of it.
    pub fn raise(&self, page: u64, want: Want) -> Result<(), Broken> {
        self.check()?;
        self.counters.fault();
        self.apply(page, &mut lock(&self.slots[page as usize].0), Event::Fault(want), None)
    }

    /// Returns once the access may be there. The caller tries again, and
    /// faults again if the page was taken away meanwhile.
    pub fn fault(&self, page: u64, want: Want) -> Result<(), Broken> {
        self.counters.fault();
        let (slot, woken) = &self.slots[page as usize];
        let mut slot = lock(slot);
        let before = slot.wakes;
        self.apply(page, &mut slot, Event::Fault(want), None)?;
        while slot.wakes == before {
            self.check()?;
            slot = woken.wait(slot).expect("no thread died with the lock");
        }
        Ok(())
    }

    /// Whether the servers still share the memory. A processor that spins on
    /// a page it has never faults, so whoever runs it has to ask.
    pub fn check(&self) -> Result<(), Broken> {
        self.ending.check()
    }

    /// Returns once sharing has broken. A thread the kernel stopped at a page
    /// raises nothing more, so on real memory someone has to wait here.
    pub fn until_broken(&self) -> Broken {
        self.ending.until_broken()
    }

    /// Gives the page back to its home, unless it is in use or at home here.
    pub fn evict(&self, page: u64) -> Result<(), Broken> {
        self.apply(page, &mut lock(&self.slots[page as usize].0), Event::Evict, None)
    }

    pub fn tell(&self, aside: Aside) -> Result<(), Broken> {
        self.send(Frame::Aside(aside))
    }

    /// Waits for the next aside of the other server. One thread does this.
    pub fn next_aside(&self) -> Result<Aside, Broken> {
        lock(&self.told).recv().map_err(|_| Broken("the connection is closed".into()))
    }

    /// Says that the machine has ended, so that the other server does not take
    /// the end of the connection for a failure. Does not wait.
    pub fn leave(&self) -> Result<(), Broken> {
        self.send(Frame::Bye)
    }

    pub fn left(&self) -> bool {
        self.ending.left()
    }

    /// Goes on serving the other server until it needs nothing more either.
    pub fn finish(&self) -> Result<(), Broken> {
        self.leave()?;
        self.ending.wait()
    }

    pub fn counts(&self) -> Counts {
        self.counters.read()
    }

    /// The pages this server had to wait for most often, and how often.
    pub fn busiest(&self, most: usize) -> Vec<(u64, u64)> {
        let mut pages: Vec<_> = (0..).zip(&self.slots).map(|(page, (slot, _))| (page, lock(slot).wakes)).collect();
        pages.sort_unstable_by_key(|(_, wakes)| std::cmp::Reverse(*wakes));
        pages.truncate(most);
        pages
    }

    pub(crate) fn apply(
        &self,
        page: u64,
        slot: &mut Slot,
        event: Event,
        bytes: Option<Box<PageBytes>>,
    ) -> Result<(), Broken> {
        let (next, actions) = slot.page.step(event).map_err(|violation| Broken(violation.to_string()))?;
        slot.page = next;
        let mut bytes = bytes;
        for action in actions {
            match action {
                Action::Install(access) => {
                    let bytes = bytes.take().ok_or_else(|| Broken("a page came without bytes".into()))?;
                    self.memory.install(page, bytes, access).map_err(failed)?;
                    if slot.borrowed() && !slot.queued {
                        slot.queued = true;
                        self.cache.push(page);
                    }
                }
                Action::Protect => self.memory.protect(page).map_err(failed)?,
                Action::Unprotect => self.memory.unprotect(page).map_err(failed)?,
                Action::Drop => self.memory.drop_page(page).map_err(failed)?,
                Action::Send(message) => self.send_page(page, message)?,
                Action::Wake => {
                    slot.wakes += 1;
                    self.memory.wake(page).map_err(failed)?;
                    self.slots[page as usize].1.notify_all();
                }
                Action::StartHold => {
                    self.holds.send((Instant::now() + HOLD, page)).map_err(|_| Broken("the timer ended".into()))?;
                }
            }
        }
        Ok(())
    }

    fn send_page(&self, page: u64, message: Message) -> Result<(), Broken> {
        let bytes = match message.carries_page() {
            true => {
                self.counters.page_sent();
                Some(self.memory.read(page).map_err(failed)?)
            }
            false => None,
        };
        self.send(Frame::Page { page, message, bytes })
    }

    fn send(&self, frame: Frame) -> Result<(), Broken> {
        self.outgoing.send(frame).map_err(|_| Broken("the connection is closed".into()))
    }

    fn transmit(&self, frames: &Receiver<Frame>, mut to: BufWriter<TcpStream>) -> Result<(), Broken> {
        while let Ok(first) = frames.recv() {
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
        Ok(())
    }

    fn receive(&self, mut from: BufReader<TcpStream>) -> Result<(), Broken> {
        loop {
            match wire::read(&mut from).map_err(failed)? {
                Frame::Hello(_) => return Err(Broken("a second hello".into())),
                Frame::Bye => {
                    self.ending.peer_said_bye();
                }
                // Handled by who waits for them: were it done here, one that
                // touches a missing page would wait for this very thread.
                Frame::Aside(aside) => self.asides.send(aside).map_err(|_| Broken("nobody hears asides".into()))?,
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

    fn end_holds(&self, due: &Receiver<(Instant, u64)>) {
        for (at, page) in due {
            thread::sleep(at.saturating_duration_since(Instant::now()));
            let done = self.apply(page, &mut lock(&self.slots[page as usize].0), Event::HoldOver, None);
            self.note(done);
        }
    }

    /// Keeps the first failure and tells everyone who waits of it.
    pub(crate) fn note(&self, result: Result<(), Broken>) {
        let Err(broken) = result else { return };
        self.ending.broke(broken);
        for (slot, woken) in &self.slots {
            // Taken so that a fault between its look and its wait is not missed.
            drop(lock(slot));
            woken.notify_all();
        }
    }
}
