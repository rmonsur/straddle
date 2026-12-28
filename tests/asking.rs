//! Questions one server asks the other, and waits for.

#[allow(dead_code)]
mod common;

use std::sync::atomic::Ordering;
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::Duration;

use common::{engines, Way};
use straddle::aside::{Aside, DeviceAccess, Question, Space};
use straddle::ending::Broken;
use straddle::engine::Engine;
use straddle::soft_memory::SoftMemory;
use straddle::wire::Layout;

const LAYOUT: Layout = Layout { pages: 4, split: 2 };
const SILENCE: Duration = Duration::from_millis(1500);
const SOON: Duration = Duration::from_secs(5);
const ASKERS: u64 = 4;
const ASKS: u64 = 50;

type Pair = (Arc<Engine<SoftMemory>>, Arc<Engine<SoftMemory>>);

fn pair() -> Pair {
    engines(LAYOUT, Way::default().channels(), |soft, _| soft)
}

/// What a call that may wait for ever comes to, if it does soon.
fn soon<T: Send + 'static>(call: impl FnOnce() -> T + Send + 'static) -> Option<T> {
    let (tell, told) = mpsc::channel();
    thread::spawn(move || tell.send(call()));
    told.recv_timeout(SOON).ok()
}

/// Answers each question with the address it asks for.
fn echo(engine: Arc<Engine<SoftMemory>>) {
    thread::spawn(move || -> Result<(), Broken> {
        loop {
            if let Aside::Ask(Question::Access(access)) = engine.next_aside()? {
                engine.answer(access.address)?;
            }
        }
    });
}

fn at(address: u64) -> Question {
    Question::Access(DeviceAccess { space: Space::Memory, address, length: 4, value: None })
}

#[test]
fn whoever_asks_gets_the_answer_to_its_own_question() {
    let (first, second) = pair();
    echo(first);
    let askers: Vec<_> = (0..ASKERS)
        .map(|asker| {
            let engine = second.clone();
            thread::spawn(move || {
                soon(move || (0..ASKS).map(|ask| asker * ASKS + ask).all(|ask| engine.ask(at(ask)) == Ok(ask)))
            })
        })
        .collect();
    for asker in askers {
        assert_eq!(asker.join().expect("no panic"), Some(true));
    }
}

#[test]
fn a_question_ends_with_the_sharing() {
    let way = Way::default();
    let cut = way.cut.clone();
    let (mut to_second, mut to_first) = way.channels();
    to_second.give_up_after(SILENCE).expect("a limit");
    to_first.give_up_after(SILENCE).expect("a limit");
    let (_first, second) = engines(LAYOUT, (to_second, to_first), |soft, _| soft);
    cut.store(true, Ordering::Relaxed);
    let asks = second.clone();
    let answer = soon(move || asks.ask(Question::Time)).expect("it does not wait for ever");
    assert!(answer.is_err_and(|broken| broken.0.contains("silent")));
    let again = soon(move || second.ask(Question::Rate)).expect("nor does the next");
    assert!(again.is_err());
}

#[test]
fn an_answer_nobody_asked_for_ends_the_sharing() {
    let (first, second) = pair();
    first.answer(1).expect("it can be sent");
    let broken = soon(move || second.until_broken()).expect("it is noticed");
    assert!(broken.0.contains("nobody asked"), "{broken}");
}
