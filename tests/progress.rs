//! An instruction can need several pages at once, such as page tables it
//! marks. With the servers some way apart it must still get them all.

#[allow(dead_code)]
mod common;

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::Duration;

use common::{engines, Way};
use straddle::engine::Engine;
use straddle::protocol::Want;
use straddle::soft_memory::SoftMemory;
use straddle::wire::Layout;

const LAYOUT: Layout = Layout { pages: 4, split: 2 };
/// One way, about as between two servers of one zone.
const AWAY: Duration = Duration::from_micros(250);
const INSTRUCTIONS: usize = 20;
/// Without contention an instruction needs three tries.
const MOST_TRIES: usize = 40;

/// Tries as a processor does: each try stops at the first page it lacks.
fn write_both(engine: &Engine<SoftMemory>) -> usize {
    for tries in 1.. {
        let lacking = (0..2).find(|&page| engine.memory.store(page, 0, 1).is_err());
        match lacking {
            Some(page) => engine.fault(page, Want::Write).expect("the servers share"),
            None => return tries,
        }
        assert!(tries < MOST_TRIES * INSTRUCTIONS, "no progress");
    }
    unreachable!("it tries until it has both")
}

#[test]
fn an_instruction_gets_both_its_pages_while_the_other_server_reads_them() {
    let way = Way { away: AWAY, ..Way::default() };
    let (first, second) = engines(LAYOUT, way.channels(), |soft, _| soft);
    let done = Arc::new(AtomicBool::new(false));
    let (reader, over) = (first.clone(), done.clone());
    let reads = thread::spawn(move || {
        while !over.load(Ordering::Relaxed) {
            for page in 0..2 {
                if reader.memory.load(page, 0).is_err() {
                    reader.fault(page, Want::Read).expect("the servers share");
                }
            }
        }
    });
    let tries: Vec<_> = (0..INSTRUCTIONS).map(|_| write_both(&second)).collect();
    done.store(true, Ordering::Relaxed);
    reads.join().expect("the reader ends");
    let worst = tries.iter().max().expect("some");
    assert!(*worst <= MOST_TRIES, "{tries:?}");
}
