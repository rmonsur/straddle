//! Memory whose access rights are checked in software: stands in for the
//! machine's memory in tests, on any system.

use std::io;
use std::sync::{Mutex, MutexGuard};

use crate::engine::Memory;
use crate::protocol::{Access, Want};
use crate::wire::{PageBytes, PAGE_SIZE};

const WORD: usize = size_of::<u64>();
pub const WORDS: usize = PAGE_SIZE / WORD;

struct Page {
    access: Access,
    bytes: Option<Box<PageBytes>>,
}

pub struct SoftMemory {
    pages: Vec<Mutex<Page>>,
}

/// The access needed is not there: the page has to be faulted in.
#[derive(Debug, PartialEq, Eq)]
pub struct Fault(pub Want);

impl SoftMemory {
    /// `at_home` says which pages this server is the home of.
    pub fn new(pages: u64, at_home: impl Fn(u64) -> bool) -> Self {
        let page = |number| match at_home(number) {
            true => Page { access: Access::Exclusive, bytes: Some(Box::new([0; PAGE_SIZE])) },
            false => Page { access: Access::Invalid, bytes: None },
        };
        Self { pages: (0..pages).map(|number| Mutex::new(page(number))).collect() }
    }

    fn page(&self, page: u64) -> MutexGuard<'_, Page> {
        self.pages[page as usize].lock().expect("no thread died with the page")
    }

    pub fn load(&self, page: u64, word: usize) -> Result<u64, Fault> {
        self.change(page, word, Want::Read, |value| value)
    }

    pub fn store(&self, page: u64, word: usize, value: u64) -> Result<(), Fault> {
        self.change(page, word, Want::Write, |_| value).map(|_| ())
    }

    /// Adds without tearing, and answers what was there before.
    pub fn add(&self, page: u64, word: usize, more: u64) -> Result<u64, Fault> {
        self.change(page, word, Want::Write, |value| value + more)
    }

    fn change(&self, page: u64, word: usize, want: Want, to: impl Fn(u64) -> u64) -> Result<u64, Fault> {
        let mut page = self.page(page);
        if !page.access.allows(want) {
            return Err(Fault(want));
        }
        let bytes = page.bytes.as_mut().expect("a page that may be read has bytes");
        let place = &mut bytes[word * WORD..(word + 1) * WORD];
        let value = u64::from_le_bytes(place.try_into().expect("a word"));
        if want == Want::Write {
            place.copy_from_slice(&to(value).to_le_bytes());
        }
        Ok(value)
    }
}

impl Memory for SoftMemory {
    fn install(&self, page: u64, bytes: Box<PageBytes>, access: Access) -> io::Result<()> {
        *self.page(page) = Page { access, bytes: Some(bytes) };
        Ok(())
    }

    fn protect(&self, page: u64) -> io::Result<()> {
        self.page(page).access = Access::Shared;
        Ok(())
    }

    fn unprotect(&self, page: u64) -> io::Result<()> {
        self.page(page).access = Access::Exclusive;
        Ok(())
    }

    fn read(&self, page: u64) -> io::Result<Box<PageBytes>> {
        self.page(page).bytes.clone().ok_or_else(|| io::ErrorKind::NotFound.into())
    }

    fn drop_page(&self, page: u64) -> io::Result<()> {
        *self.page(page) = Page { access: Access::Invalid, bytes: None };
        Ok(())
    }

    /// Whoever faults on this memory waits in `Engine::fault`.
    fn wake(&self, _page: u64) -> io::Result<()> {
        Ok(())
    }
}
