//! Keeps the second server's clock at the first's, from questions over the
//! network. Counters are of ticks, and wrap.

/// One question for the time: when it was asked and answered on this server's
/// counter, and what the first server's machine showed.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Asked {
    pub asked: u64,
    pub there: u64,
    pub answered: u64,
}

/// How far the machine's counter is from this server's, and by how much that
/// can be wrong.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Offset {
    pub ticks: u64,
    pub off_by: u64,
}

impl Asked {
    /// The answer is from some time between the question and its arrival.
    fn offset(self) -> Offset {
        let half = self.answered.wrapping_sub(self.asked) / 2;
        Offset { ticks: self.there.wrapping_sub(self.asked.wrapping_add(half)), off_by: half }
    }
}

impl Offset {
    /// Of many questions, the one answered fastest tells most.
    pub fn best(all: impl IntoIterator<Item = Asked>) -> Option<Self> {
        all.into_iter().map(Asked::offset).min_by_key(|offset| offset.off_by)
    }

    /// The least change that brings `used` to where the true offset can be.
    /// None is needed while it may be right, so that noise moves no clock.
    pub fn correction(self, used: u64) -> i64 {
        let away = self.ticks.wrapping_sub(used) as i64;
        let off_by = i64::try_from(self.off_by).unwrap_or(i64::MAX);
        match away {
            _ if away > off_by => away - off_by,
            _ if away < -off_by => away + off_by,
            _ => 0,
        }
    }
}

/// Whether two counters tick alike but for what corrections can make up for.
pub fn tick_alike(one_khz: u64, other_khz: u64) -> bool {
    const MOST_APART: u64 = 1000;
    one_khz.abs_diff(other_khz) <= one_khz / MOST_APART
}

#[cfg(test)]
mod tests {
    use super::*;

    const BEHIND: u64 = 1_000_000;

    /// A question whose answer took `there` ticks to go and `back` to return.
    fn question(asked: u64, there: u64, back: u64) -> Asked {
        Asked { asked, there: (asked + there).wrapping_sub(BEHIND), answered: asked + there + back }
    }

    #[test]
    fn the_true_offset_is_within_what_is_told_however_uneven_the_way() {
        for (there, back) in [(100, 100), (190, 10), (0, 200)] {
            let offset = question(5000, there, back).offset();
            let truth = 0_u64.wrapping_sub(BEHIND);
            assert!((offset.ticks.wrapping_sub(truth) as i64).unsigned_abs() <= offset.off_by, "{there} {back}");
        }
    }

    #[test]
    fn the_fastest_answer_is_trusted() {
        let best = Offset::best([question(0, 900, 100), question(5000, 40, 60), question(9000, 300, 10)]);
        assert_eq!(best.map(|offset| offset.off_by), Some(50));
        assert_eq!(Offset::best([]), None);
    }

    #[test]
    fn a_clock_that_may_be_right_is_left_alone_and_one_that_is_not_moves_least() {
        let known = Offset { ticks: 1000, off_by: 50 };
        assert_eq!([950, 1000, 1050].map(|used| known.correction(used)), [0; 3]);
        assert_eq!(known.correction(900), 50);
        assert_eq!(known.correction(1100), -50);
        let around_zero = Offset { ticks: 10, off_by: 5 };
        assert_eq!(around_zero.correction(10_u64.wrapping_sub(20)), 15);
    }

    #[test]
    fn servers_whose_counters_differ_too_much_are_told_apart() {
        assert!(tick_alike(2_800_000, 2_800_214));
        assert!(!tick_alike(2_800_000, 2_600_000));
    }
}
