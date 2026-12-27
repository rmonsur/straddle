//! What the machine's kernel and the VMM have agreed on. The kernel's half is
//! `guest/*.patch`, which a test here reads.

use crate::aside::Aside;

/// Written: interrupt a processor.
pub const INTERRUPT: u64 = 0x620;
/// Written: start the other server's processor at this address.
pub const START: u64 = 0x624;
/// Written: which register of the IOAPIC `IOAPIC_DATA` reaches.
pub const IOAPIC_INDEX: u64 = 0x628;
pub const IOAPIC_DATA: u64 = 0x62c;
/// How many ports there are from `INTERRUPT` on.
pub const PORTS: u64 = 0x10;

const PROCESSOR_SHIFT: u32 = 8;
const VECTOR: u64 = 0xff;

/// What the kernel wrote to `INTERRUPT`: the processor above the vector.
pub fn interrupt_of(written: u64) -> Aside {
    Aside::Interrupt { processor: (written >> PROCESSOR_SHIFT) as u32, vector: (written & VECTOR) as u8 }
}

#[cfg(test)]
mod tests {
    use super::*;

    const PATCH: &str = include_str!("../guest/0001-x86-apic-processors-on-two-servers.patch");

    fn in_the_patch(name: &str) -> u64 {
        let value = PATCH
            .lines()
            .find_map(|line| line.strip_prefix("+#define ")?.strip_prefix(name)?.split_whitespace().next())
            .unwrap_or_else(|| panic!("the patch has no {name}"));
        match value.strip_prefix("0x") {
            Some(digits) => u64::from_str_radix(digits, 16),
            None => value.parse(),
        }
        .expect("a number")
    }

    #[test]
    fn the_kernel_uses_the_same_ports() {
        assert_eq!(in_the_patch("STRADDLE_IPI"), INTERRUPT);
        assert_eq!(in_the_patch("STRADDLE_START"), START);
        assert_eq!(in_the_patch("STRADDLE_IOAPIC_INDEX"), IOAPIC_INDEX);
        assert_eq!(in_the_patch("STRADDLE_IOAPIC_DATA"), IOAPIC_DATA);
        assert_eq!(in_the_patch("IPI_APICID_SHIFT"), u64::from(PROCESSOR_SHIFT));
    }

    #[test]
    fn an_interrupt_names_its_processor_and_vector() {
        assert_eq!(interrupt_of(0x1fd), Aside::Interrupt { processor: 1, vector: 0xfd });
    }
}
