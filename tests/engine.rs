//! Two engines in one process: the limit on borrowed pages, and goodbyes.

use std::net::{TcpListener, TcpStream};
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant};

use straddle::engine::{at_home, Engine, Server};
use straddle::protocol::Want;
use straddle::secure::{Channel, Key};
use straddle::soft_memory::SoftMemory;
use straddle::wire::Layout;

const LAYOUT: Layout = Layout { pages: 200, split: 20 };
const MACHINE: &str = "a machine";
const MOST: usize = 8;
const PASSES: u64 = 3;
const PATIENCE: Duration = Duration::from_secs(10);

fn engine(server: Server, channel: Channel) -> Arc<Engine<SoftMemory>> {
    let memory = SoftMemory::new(LAYOUT.pages, |page| at_home(LAYOUT, server, page));
    Engine::start(memory, LAYOUT, server, channel).expect("the servers agree")
}

/// Each engine starts by waiting for the other, so one starts on a thread.
fn pair() -> (Arc<Engine<SoftMemory>>, Arc<Engine<SoftMemory>>) {
    let listener = TcpListener::bind("127.0.0.1:0").expect("a port");
    let address = listener.local_addr().expect("its address");
    let key = Key::try_from([1; 32].as_slice()).expect("a key");
    let its_key = key.clone();
    let second = thread::spawn(move || {
        let channel = Channel::accept(&listener, &its_key, MACHINE, |_, why| panic!("{why}")).expect("the first");
        engine(Server::Second, channel)
    });
    let stream = TcpStream::connect(address).expect("the second");
    let first = engine(Server::First, Channel::connect(stream, &key, MACHINE).expect("the second"));
    (first, second.join().expect("the second starts"))
}

fn add(engine: &Engine<SoftMemory>, page: u64) -> u64 {
    loop {
        match engine.memory.add(page, 0, page + 1) {
            Ok(before) => return before,
            Err(_) => engine.fault(page, Want::Write).expect("the servers share"),
        }
    }
}

fn within_patience(what: &str, holds: impl Fn() -> bool) {
    let started = Instant::now();
    while !holds() {
        assert!(started.elapsed() < PATIENCE, "not in time: {what}");
        thread::sleep(Duration::from_millis(1));
    }
}

#[test]
fn borrowed_pages_stay_under_the_limit_and_keep_what_was_written() {
    let (first, second) = pair();
    let keeper = first.clone();
    thread::spawn(move || keeper.keep_under(MOST));
    for pass in 0..PASSES {
        for page in 0..LAYOUT.pages {
            assert_eq!(add(&first, page), pass * (page + 1), "page {page} in pass {pass}");
        }
    }
    within_patience("the limit holds", || first.borrowed() <= MOST);
    let busiest = first.busiest(1);
    assert!(busiest[0].0 >= LAYOUT.split && busiest[0].1 >= PASSES, "{busiest:?}");
    // The last pages may still be on their way.
    let least = PASSES * (LAYOUT.pages - LAYOUT.split) - MOST as u64;
    within_patience("the pages went back", || second.counts().pages_received >= least);
}

#[test]
fn a_goodbye_reaches_the_other_server_and_is_no_failure() {
    let (first, second) = pair();
    assert!(!second.left());
    first.leave().expect("the servers share");
    within_patience("the goodbye arrives", || second.left());
    second.check().expect("nothing broke");
}
