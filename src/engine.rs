//! Runs the protocol for every page of a machine, over one connection.

use std::io::{self, Write};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError, RwLock};
use std::thread;
use std::time::{Duration, Instant};

use crate::aside::Aside;
use crate::asking::Asking;
use crate::cache::Cache;
use crate::counts::{Counters, Counts};
use crate::ending::{Broken, Ending, Over};
use crate::hold::Hold;
use crate::home::HomePage;
use crate::protocol::{Access, Action, Event, Message, Want};
use crate::remote::RemotePage;
use crate::secure::Channel;
use crate::slot::{Page, Slot};
use crate::wire::{self, Frame, Layout, PageBytes};

/// How often one that waits for the other server looks whether what it waits
/// for still can come.
pub(crate) const LOOK_EVERY: Duration = Duration::from_millis(50);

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
    pub(crate) layout: Layout,
    pub(crate) slots: Vec<(Mutex<Slot>, Condvar)>,
    pub(crate) cache: Cache,
    /// Held to read while a page that was given away is not yet gone here.
    giving: RwLock<()>,
    outgoing: Sender<Frame>,
    short_holds: Sender<(Instant, u64)>,
    long_holds: Sender<(Instant, u64)>,
    pub(crate) ending: Ending,
    pub(crate) counters: Counters,
    pub(crate) asides: Sender<Aside>,
    told: Mutex<Receiver<Aside>>,
    pub(crate) asking: Asking,
}

pub fn at_home(layout: Layout, server: Server, page: u64) -> bool {
    (page < layout.split) == (server == Server::First)
}

pub(crate) fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().expect("no thread died with the lock")
}

pub(crate) fn failed(error: io::Error) -> Broken {
    Broken(error.to_string())
}

impl<M: Memory> Engine<M> {
    /// Agrees on the layout with the other server, then serves its requests.
    pub fn start(memory: M, layout: Layout, server: Server, channel: Channel) -> io::Result<Arc<Self>> {
        let Channel { reader: mut from, writer: mut to } = channel;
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
        let (short_holds, short_due) = mpsc::channel();
        let (long_holds, long_due) = mpsc::channel();
        let (asides, told) = mpsc::channel();
        let engine = Arc::new(Self {
            memory,
            layout,
            slots: (0..layout.pages).map(slot).collect(),
            cache: Cache::default(),
            giving: RwLock::default(),
            outgoing,
            short_holds,
            long_holds,
            ending: Ending::default(),
            counters: Counters::default(),
            asides,
            told: Mutex::new(told),
            asking: Asking::default(),
        });
        // Sending has a thread of its own: were the receiver to send, two
        // full connections could leave each server waiting for the other.
        let (sender, receiver) = (engine.clone(), engine.clone());
        thread::spawn(move || sender.note(sender.transmit(&frames, to)));
        thread::spawn(move || receiver.note(receiver.receive(from)));
        // Holds of one length end in the order they began.
        for due in [short_due, long_due] {
            let timer = engine.clone();
            thread::spawn(move || timer.end_holds(&due));
        }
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
            slot = woken.wait_timeout(slot, LOOK_EVERY).expect("no thread died with the lock").0;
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

    /// Waits for the next aside of the other server, for ever once sharing
    /// has broken: `until_over` tells of that. One thread does this.
    pub fn next_aside(&self) -> Result<Aside, Broken> {
        lock(&self.told).recv().map_err(|_| Broken("nobody passes asides on".into()))
    }

    /// Says that the machine has ended, so that the other server does not take
    /// the end of the connection for a failure. Does not wait.
    pub fn leave(&self) -> Result<(), Broken> {
        self.send(Frame::Bye)
    }

    pub fn left(&self) -> bool {
        self.ending.left()
    }

    pub fn left_by_us(&self) -> bool {
        self.ending.left_by_us()
    }

    /// Returns once the other server has left or sharing has broken.
    pub fn until_over(&self) -> Over {
        self.ending.until_over()
    }

    /// Goes on serving the other server until it needs nothing more either.
    pub fn finish(&self) -> Result<(), Broken> {
        self.leave()?;
        self.ending.wait()
    }

    pub fn counts(&self) -> Counts {
        self.counters.read()
    }

    /// Whoever calls it, a failure ends the sharing: the page's state has
    /// moved on, and the memory or the other server has not.
    pub(crate) fn apply(
        &self,
        page: u64,
        slot: &mut Slot,
        event: Event,
        bytes: Option<Box<PageBytes>>,
    ) -> Result<(), Broken> {
        let done = self.step(page, slot, event, bytes);
        self.note(done.clone());
        done
    }

    fn step(&self, page: u64, slot: &mut Slot, event: Event, bytes: Option<Box<PageBytes>>) -> Result<(), Broken> {
        let (next, actions) = slot.page.step(event).map_err(|violation| Broken(violation.to_string()))?;
        slot.page = next;
        let mut bytes = bytes;
        // What is given away may leave before it is gone here, which saves the
        // other server the wait: `settled` keeps that from being seen.
        let _giving =
            actions.contains(&Action::Drop).then(|| self.giving.read().unwrap_or_else(PoisonError::into_inner));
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
                Action::Send(message) => self.send(self.frame(page, message)?)?,
                Action::Wake => {
                    slot.wakes += 1;
                    self.memory.wake(page).map_err(failed)?;
                    self.slots[page as usize].1.notify_all();
                }
                Action::StartHold => self.start_hold(page, slot)?,
            }
        }
        Ok(())
    }

    /// Waits until the pages given away by now are gone here. All that is newer
    /// than they are comes by one thread, which calls this first: so whoever
    /// here sees something newer can no longer read an older copy.
    pub(crate) fn settled(&self) {
        drop(self.giving.write().unwrap_or_else(PoisonError::into_inner));
    }

    fn start_hold(&self, page: u64, slot: &mut Slot) -> Result<(), Broken> {
        let now = Instant::now();
        let (holds, hold) = slot.holds.next(now);
        slot.holds = holds;
        let timer = match hold {
            Hold::Short => &self.short_holds,
            Hold::Long => &self.long_holds,
        };
        timer.send((now + hold.length(), page)).map_err(|_| Broken("the timer ended".into()))
    }

    fn frame(&self, page: u64, message: Message) -> Result<Frame, Broken> {
        let bytes = match message.carries_page() {
            true => {
                self.counters.page_sent();
                Some(self.memory.read(page).map_err(failed)?)
            }
            false => None,
        };
        Ok(Frame::Page { page, message, bytes })
    }

    pub(crate) fn send(&self, frame: Frame) -> Result<(), Broken> {
        self.outgoing.send(frame).map_err(|_| Broken("the connection is closed".into()))
    }

    fn end_holds(&self, due: &Receiver<(Instant, u64)>) {
        for (at, page) in due {
            thread::sleep(at.saturating_duration_since(Instant::now()));
            if self.apply(page, &mut lock(&self.slots[page as usize].0), Event::HoldOver, None).is_err() {
                return;
            }
        }
    }

    /// Keeps the first failure, which `until_over` and `check` tell of.
    pub(crate) fn note(&self, result: Result<(), Broken>) {
        if let Err(broken) = result {
            self.ending.broke(broken);
        }
    }
}
