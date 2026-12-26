//! Memory whose access rights the kernel enforces: a memfd, mapped once, with
//! userfaultfd on the mapping. A virtual machine can run on this mapping.

use std::fs::File;
use std::io;
use std::os::fd::{AsRawFd, FromRawFd};
use std::os::unix::fs::FileExt;
use std::ptr;
use std::sync::atomic::AtomicU64;

use crate::ending::Broken;
use crate::engine::{Engine, Memory, Server};
use crate::protocol::Access;
use crate::userfault::Userfault;
use crate::wire::{Layout, PageBytes, PAGE_SIZE};

const PAGE: u64 = PAGE_SIZE as u64;

pub struct RealMemory {
    file: File,
    start: *mut u8,
    pages: u64,
    userfault: Userfault,
    /// Whether the mapping was made here, and so ends with this value.
    own: bool,
}

// SAFETY: the mapping lives as long as the value, and it is only reached
// through atomics and the kernel.
unsafe impl Send for RealMemory {}
// SAFETY: as above.
unsafe impl Sync for RealMemory {}

fn checked(done: i32) -> io::Result<()> {
    match done {
        0 => Ok(()),
        _ => Err(io::Error::last_os_error()),
    }
}

impl RealMemory {
    pub fn new(layout: Layout, server: Server) -> io::Result<Self> {
        let length = layout.pages * PAGE;
        // SAFETY: the name is a C string, and the call takes no other pointer.
        let fd = unsafe { libc::memfd_create(c"straddle".as_ptr(), libc::MFD_CLOEXEC) };
        if fd < 0 {
            return Err(io::Error::last_os_error());
        }
        // SAFETY: the call returned a new descriptor that nothing else owns.
        let file = unsafe { File::from_raw_fd(fd) };
        file.set_len(length)?;
        let access = libc::PROT_READ | libc::PROT_WRITE;
        // SAFETY: a new mapping of a file of this length, at a place the kernel picks.
        let start =
            unsafe { libc::mmap(ptr::null_mut(), length as usize, access, libc::MAP_SHARED, file.as_raw_fd(), 0) };
        if start == libc::MAP_FAILED {
            return Err(io::Error::last_os_error());
        }
        // SAFETY: the mapping was made just now for the whole file, and ends with the value.
        let mut memory = unsafe { Self::over(file, start.cast(), layout, server) }?;
        memory.own = true;
        Ok(memory)
    }

    /// Takes over the rights to a mapping that is there already, such as a
    /// virtual machine's memory. Nothing may have been written to it yet.
    ///
    /// # Safety
    ///
    /// `start` must be a shared mapping of all of `file` from its start, and
    /// stay mapped for as long as this value lives.
    pub unsafe fn over(file: File, start: *mut u8, layout: Layout, server: Server) -> io::Result<Self> {
        let memory = Self { file, start, pages: layout.pages, userfault: Userfault::new()?, own: false };
        memory.userfault.register(memory.address(0), layout.pages * PAGE)?;
        // Pages at home are there from the start; the others fault.
        let (first, pages) = match server {
            Server::First => (0, layout.split),
            Server::Second => (layout.split, layout.pages - layout.split),
        };
        memory.allocate(0, first, pages)?;
        Ok(memory)
    }

    fn allocate(&self, mode: i32, page: u64, pages: u64) -> io::Result<()> {
        // SAFETY: the call takes an open descriptor and plain numbers.
        checked(unsafe { libc::fallocate(self.file.as_raw_fd(), mode, (page * PAGE) as i64, (pages * PAGE) as i64) })
    }

    fn address(&self, page: u64) -> u64 {
        self.start as u64 + page * PAGE
    }

    /// A word of the memory. Touching it may stop the thread until the other
    /// server has given the page.
    pub fn word(&self, page: u64, word: usize) -> &AtomicU64 {
        let at = page as usize * PAGE_SIZE + word * size_of::<u64>();
        assert!(at + size_of::<u64>() <= self.pages as usize * PAGE_SIZE, "a word outside the memory");
        // SAFETY: inside the mapping, aligned, and only ever reached as an atomic.
        unsafe { AtomicU64::from_ptr(self.start.add(at).cast()) }
    }
}

impl Drop for RealMemory {
    fn drop(&mut self) {
        if !self.own {
            return;
        }
        // SAFETY: the mapping is this value's own, and nothing borrows it any more.
        unsafe { libc::munmap(self.start.cast(), self.pages as usize * PAGE_SIZE) };
    }
}

impl Memory for RealMemory {
    fn install(&self, page: u64, bytes: Box<PageBytes>, access: Access) -> io::Result<()> {
        self.userfault.copy(self.address(page), bytes.as_slice(), access != Access::Exclusive)
    }

    fn protect(&self, page: u64) -> io::Result<()> {
        self.userfault.protect(self.address(page), PAGE, true)
    }

    fn unprotect(&self, page: u64) -> io::Result<()> {
        self.userfault.protect(self.address(page), PAGE, false)
    }

    /// Reads the file, not the mapping, so it never faults.
    fn read(&self, page: u64) -> io::Result<Box<PageBytes>> {
        let mut bytes = Box::new([0; PAGE_SIZE]);
        self.file.read_exact_at(bytes.as_mut_slice(), page * PAGE)?;
        Ok(bytes)
    }

    fn drop_page(&self, page: u64) -> io::Result<()> {
        self.allocate(libc::FALLOC_FL_PUNCH_HOLE | libc::FALLOC_FL_KEEP_SIZE, page, 1)
    }

    fn wake(&self, page: u64) -> io::Result<()> {
        self.userfault.wake(self.address(page), PAGE)
    }
}

impl Engine<RealMemory> {
    /// Hands every fault to the protocol. It never waits for the other
    /// server, so one thread serves all processors. Returns only on failure,
    /// which `until_broken` then tells of.
    pub fn serve_faults(&self) {
        loop {
            let raised = match self.memory.userfault.next() {
                Ok(fault) => self.raise((fault.address - self.memory.address(0)) / PAGE, fault.want),
                Err(error) => Err(Broken(error.to_string())),
            };
            if raised.is_err() {
                return self.note(raised);
            }
        }
    }
}
