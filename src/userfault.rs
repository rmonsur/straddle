//! The few calls of Linux's userfaultfd that the machine's memory needs.
//! The numbers and structs are those of `linux/userfaultfd.h`.

use std::fs::File;
use std::io::{self, Read};
use std::os::fd::{AsRawFd, FromRawFd};

use crate::protocol::Want;

const API: u64 = 0xAA;
const FEATURE_WRITE_PROTECT: u64 = 1 << 0;
const FEATURE_MISSING_SHMEM: u64 = 1 << 5;
const FEATURE_WRITE_PROTECT_SHMEM: u64 = 1 << 12;

const REGISTER_MISSING: u64 = 1 << 0;
const REGISTER_WRITE_PROTECT: u64 = 1 << 1;

const COPY_WAKE_NOBODY: u64 = 1 << 0;
const COPY_PROTECTED: u64 = 1 << 1;
const PROTECT: u64 = 1 << 0;
const UNPROTECT_WAKE_NOBODY: u64 = 1 << 1;

const MESSAGE: usize = 32;
const EVENT_PAGE_FAULT: u8 = 0x12;
const FLAGS_AT: usize = 8;
const ADDRESS_AT: usize = 16;
const FAULT_WRITE: u64 = 1 << 0;
const FAULT_PROTECTED: u64 = 1 << 1;

const IOC_READ: u32 = 2;
const IOC_READ_WRITE: u32 = 3;

const CALL_AGREE: u32 = 0x3F;
const CALL_REGISTER: u32 = 0x00;
const CALL_WAKE: u32 = 0x02;
const CALL_COPY: u32 = 0x03;
const CALL_PROTECT: u32 = 0x06;

const fn code<T>(direction: u32, number: u32) -> u32 {
    (direction << 30) | ((size_of::<T>() as u32) << 16) | ((API as u32) << 8) | number
}

#[repr(C)]
struct Agree {
    api: u64,
    features: u64,
    ioctls: u64,
}

#[repr(C)]
struct Register {
    start: u64,
    length: u64,
    mode: u64,
    ioctls: u64,
}

#[repr(C)]
struct Copy {
    to: u64,
    from: u64,
    length: u64,
    mode: u64,
    copied: i64,
}

#[repr(C)]
struct Protect {
    start: u64,
    length: u64,
    mode: u64,
}

#[repr(C)]
struct Range {
    start: u64,
    length: u64,
}

pub struct Fault {
    pub address: u64,
    pub want: Want,
}

pub struct Userfault(File);

impl Userfault {
    pub fn new() -> io::Result<Self> {
        // SAFETY: the call takes only flags.
        let fd = unsafe { libc::syscall(libc::SYS_userfaultfd, libc::O_CLOEXEC) };
        if fd < 0 {
            return Err(io::Error::last_os_error());
        }
        // SAFETY: the call returned a new descriptor that nothing else owns.
        let userfault = Self(unsafe { File::from_raw_fd(fd as i32) });
        let features = FEATURE_WRITE_PROTECT | FEATURE_MISSING_SHMEM | FEATURE_WRITE_PROTECT_SHMEM;
        let mut agree = Agree { api: API, features, ioctls: 0 };
        userfault.call(code::<Agree>(IOC_READ_WRITE, CALL_AGREE), &mut agree)?;
        Ok(userfault)
    }

    fn call<T>(&self, code: u32, argument: &mut T) -> io::Result<()> {
        // SAFETY: each code is made with the struct it takes, which lives through the call.
        let done = unsafe { libc::ioctl(self.0.as_raw_fd(), code as _, argument as *mut T) };
        if done < 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(())
    }

    pub fn register(&self, start: u64, length: u64) -> io::Result<()> {
        let mode = REGISTER_MISSING | REGISTER_WRITE_PROTECT;
        let mut register = Register { start, length, mode, ioctls: 0 };
        self.call(code::<Register>(IOC_READ_WRITE, CALL_REGISTER), &mut register)
    }

    pub fn copy(&self, to: u64, bytes: &[u8], protected: bool) -> io::Result<()> {
        let mode = COPY_WAKE_NOBODY | if protected { COPY_PROTECTED } else { 0 };
        let (from, length) = (bytes.as_ptr() as u64, bytes.len() as u64);
        loop {
            let mut copy = Copy { to, from, length, mode, copied: 0 };
            match self.call(code::<Copy>(IOC_READ_WRITE, CALL_COPY), &mut copy) {
                // The process's memory map was changing: nothing was copied.
                Err(error) if error.raw_os_error() == Some(libc::EAGAIN) => {}
                done => return done,
            }
        }
    }

    pub fn protect(&self, start: u64, length: u64, protected: bool) -> io::Result<()> {
        let mode = if protected { PROTECT } else { UNPROTECT_WAKE_NOBODY };
        loop {
            let mut protect = Protect { start, length, mode };
            match self.call(code::<Protect>(IOC_READ_WRITE, CALL_PROTECT), &mut protect) {
                Err(error) if error.raw_os_error() == Some(libc::EAGAIN) => {}
                done => return done,
            }
        }
    }

    pub fn wake(&self, start: u64, length: u64) -> io::Result<()> {
        self.call(code::<Range>(IOC_READ, CALL_WAKE), &mut Range { start, length })
    }

    /// Waits for the next thread that stops at a page.
    pub fn next(&self) -> io::Result<Fault> {
        let mut message = [0; MESSAGE];
        (&self.0).read_exact(&mut message)?;
        if message[0] != EVENT_PAGE_FAULT {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "an event nobody asked for"));
        }
        let number = |at: usize| {
            let mut bytes = [0; size_of::<u64>()];
            bytes.copy_from_slice(&message[at..at + size_of::<u64>()]);
            u64::from_ne_bytes(bytes)
        };
        let writes = number(FLAGS_AT) & (FAULT_WRITE | FAULT_PROTECTED) != 0;
        Ok(Fault { address: number(ADDRESS_AT), want: if writes { Want::Write } else { Want::Read } })
    }
}
