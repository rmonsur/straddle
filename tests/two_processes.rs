//! Runs `straddle-stress` as two processes that share memory over TCP.

use std::io::{BufRead, BufReader, Read};
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

const PATIENCE: Duration = Duration::from_secs(50);
const LOOK_EVERY: Duration = Duration::from_millis(20);

fn stress(server: &str, address: &str) -> Child {
    Command::new(env!("CARGO_BIN_EXE_straddle-stress"))
        .args([server, address, "soft"])
        .stdout(Stdio::piped())
        .spawn()
        .expect("straddle-stress starts")
}

fn ends_well(child: &mut Child, until: Instant) -> bool {
    while Instant::now() < until {
        if let Some(status) = child.try_wait().expect("a child to ask") {
            return status.success();
        }
        thread::sleep(LOOK_EVERY);
    }
    child.kill().expect("a child to end");
    child.wait().expect("a child that ended");
    false
}

fn pair() -> (Child, BufReader<std::process::ChildStdout>, Child) {
    let mut first = stress("first", "127.0.0.1:0");
    let mut said = BufReader::new(first.stdout.take().expect("its output"));
    let mut address = String::new();
    said.read_line(&mut address).expect("its address");
    let second = stress("second", address.trim());
    (first, said, second)
}

#[test]
fn two_processes_lose_no_write_and_see_writes_in_order() {
    let (mut first, mut said, mut second) = pair();
    let until = Instant::now() + PATIENCE;
    let well = [ends_well(&mut first, until), ends_well(&mut second, until)];
    let mut told = String::new();
    said.read_to_string(&mut told).expect("its output");
    println!("{told}");
    assert_eq!(well, [true, true]);
}

#[test]
fn a_server_whose_peer_dies_says_so_instead_of_waiting_forever() {
    let (mut first, mut said, mut second) = pair();
    let mut sharing = String::new();
    said.read_line(&mut sharing).expect("word that they share memory");
    thread::sleep(Duration::from_millis(200));
    second.kill().expect("a child to end");
    second.wait().expect("a child that ended");
    let started = Instant::now();
    assert!(!ends_well(&mut first, started + PATIENCE), "it cannot have finished");
    assert!(started.elapsed() < Duration::from_secs(5), "it hung");
}
