//! Runs `straddle-stress` as two processes that share memory over TCP.

use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

const PATIENCE: Duration = Duration::from_secs(50);
const LOOK_EVERY: Duration = Duration::from_millis(20);

/// A file with the key of both processes, which goes with the test.
struct KeyFile(PathBuf);

impl KeyFile {
    fn new(test: &str) -> Self {
        let path = std::env::temp_dir().join(format!("straddle-{test}-{}", std::process::id()));
        let _ = std::fs::remove_file(&path);
        let mut file = OpenOptions::new().write(true).create_new(true).mode(0o600).open(&path).expect("a new file");
        file.write_all(&[7; 32]).expect("the key is written");
        Self(path)
    }
}

impl Drop for KeyFile {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

fn stress(server: &str, address: &str, key: &KeyFile) -> Child {
    Command::new(env!("CARGO_BIN_EXE_straddle-stress"))
        .args([server, address, "soft"])
        .env("STRADDLE_KEY_FILE", &key.0)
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

fn pair(key: &KeyFile) -> (Child, BufReader<std::process::ChildStdout>, Child) {
    let mut first = stress("first", "127.0.0.1:0", key);
    let mut said = BufReader::new(first.stdout.take().expect("its output"));
    let mut address = String::new();
    said.read_line(&mut address).expect("its address");
    let second = stress("second", address.trim(), key);
    (first, said, second)
}

#[test]
fn two_processes_lose_no_write_and_see_writes_in_order() {
    let key = KeyFile::new("work");
    let (mut first, mut said, mut second) = pair(&key);
    let until = Instant::now() + PATIENCE;
    let well = [ends_well(&mut first, until), ends_well(&mut second, until)];
    let mut told = String::new();
    said.read_to_string(&mut told).expect("its output");
    println!("{told}");
    assert_eq!(well, [true, true]);
}

#[test]
fn a_server_whose_peer_dies_says_so_instead_of_waiting_forever() {
    let key = KeyFile::new("death");
    let (mut first, mut said, mut second) = pair(&key);
    let mut sharing = String::new();
    said.read_line(&mut sharing).expect("word that they share memory");
    thread::sleep(Duration::from_millis(200));
    second.kill().expect("a child to end");
    second.wait().expect("a child that ended");
    let started = Instant::now();
    assert!(!ends_well(&mut first, started + PATIENCE), "it cannot have finished");
    assert!(started.elapsed() < Duration::from_secs(5), "it hung");
}
