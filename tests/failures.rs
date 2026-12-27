//! What must hold when a server is slow, fails or falls silent.

#[allow(dead_code)]
mod common;

use std::sync::atomic::Ordering;
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, Instant};

use common::{engines, Dropping, Way};
use straddle::engine::{Engine, Server};
use straddle::protocol::Want;
use straddle::wire::Layout;

const LAYOUT: Layout = Layout { pages: 4, split: 2 };
const AT_SECOND: u64 = 2;
const SLOW: Duration = Duration::from_millis(100);
const SILENCE: Duration = Duration::from_millis(1500);
const SOON: Duration = Duration::from_secs(5);

/// The first server's pages take long to drop, or cannot be.
fn pair(takes: Duration, fails: bool) -> (Arc<Engine<Dropping>>, Arc<Engine<Dropping>>) {
    engines(LAYOUT, Way::default().channels(), |soft, server| Dropping {
        soft,
        takes,
        fails: fails && server == Server::First,
    })
}

fn write(engine: &Engine<Dropping>, page: u64, value: u64) {
    while engine.memory.soft.store(page, 0, value).is_err() {
        engine.fault(page, Want::Write).expect("the servers share");
    }
}

/// How sharing broke, if it did soon.
fn breaks<M: straddle::engine::Memory>(engine: &Arc<Engine<M>>) -> Option<String> {
    let (tell, told) = mpsc::channel();
    let watched = engine.clone();
    thread::spawn(move || tell.send(watched.until_broken().to_string()));
    told.recv_timeout(SOON).ok()
}

fn read(engine: &Engine<Dropping>, page: u64) -> u64 {
    loop {
        match engine.memory.soft.load(page, 0) {
            Ok(value) => return value,
            Err(_) => engine.fault(page, Want::Read).expect("the servers share"),
        }
    }
}

/// Were it not so, a processor could see a flag that is set and then what was
/// there before it was.
#[test]
fn who_sees_something_newer_can_no_longer_read_an_old_copy() {
    const DATA: u64 = AT_SECOND;
    const FLAG: u64 = AT_SECOND + 1;
    let (first, second) = pair(SLOW, false);
    assert_eq!(read(&first, DATA), 0);
    // A page that just came is not evicted.
    thread::sleep(SLOW / 5);
    let evicts = first.clone();
    let evicted = thread::spawn(move || evicts.evict(DATA));
    thread::sleep(SLOW / 5);
    write(&second, DATA, 1);
    write(&second, FLAG, 1);
    assert_eq!(read(&first, FLAG), 1);
    let old = first.memory.soft.load(DATA, 0);
    assert!(old.is_err(), "it read the flag, and then {old:?}");
    evicted.join().expect("no panic").expect("the servers share");
}

#[test]
fn a_page_that_cannot_be_evicted_ends_sharing() {
    let (first, _second) = pair(Duration::ZERO, true);
    write(&first, AT_SECOND, 1);
    let keeper = first.clone();
    thread::spawn(move || keeper.keep_under(0));
    assert!(breaks(&first).is_some_and(|why| why.contains("does not go")));
}

#[test]
fn a_server_that_falls_silent_is_noticed_and_an_idle_one_is_not_missed() {
    let way = Way::default();
    let cut = way.cut.clone();
    let (mut to_second, mut to_first) = way.channels();
    to_second.give_up_after(SILENCE).expect("a limit");
    to_first.give_up_after(SILENCE).expect("a limit");
    let (first, second) = engines(LAYOUT, (to_second, to_first), |soft, _| soft);
    thread::sleep(2 * SILENCE);
    assert_eq!((first.check(), second.check()), (Ok(()), Ok(())), "idle, and still there");
    cut.store(true, Ordering::Relaxed);
    let since = Instant::now();
    for engine in [&first, &second] {
        assert!(breaks(engine).is_some_and(|why| why.contains("silent")), "after {:?}", since.elapsed());
    }
}

#[test]
fn a_server_that_can_no_longer_share_is_missed_by_the_other() {
    let (mut to_second, mut to_first) = Way::default().channels();
    to_second.give_up_after(SILENCE).expect("a limit");
    to_first.give_up_after(SILENCE).expect("a limit");
    let (first, second) = engines(LAYOUT, (to_second, to_first), |soft, server| Dropping {
        soft,
        takes: Duration::ZERO,
        fails: server == Server::Second,
    });
    let asks = first.clone();
    thread::spawn(move || asks.fault(AT_SECOND, Want::Write));
    assert!(breaks(&second).is_some_and(|why| why.contains("does not go")));
    assert!(breaks(&first).is_some(), "by the end of the connection, or by silence");
}
