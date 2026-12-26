//! Visits every state two servers and the messages between them can reach for
//! one page, and checks in each that a copy that may be read is the newest,
//! that a writable copy is the only one, and that everyone who waits can still
//! be served. Written as "is this copy the newest", so writes have no limit.

use std::collections::{HashMap, VecDeque};

use straddle::home::HomePage;
use straddle::protocol::{Access, Action, Event, Message, Violation, Want};
use straddle::remote::RemotePage;

const HOME: usize = 0;
const REMOTE: usize = 1;
const SIDES: [usize; 2] = [HOME, REMOTE];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
enum Processor {
    Idle,
    Waits(Want),
    Retries(Want),
}

type Sent = (Message, bool);

#[derive(Debug, Clone, PartialEq, Eq, Hash)]
struct World {
    home: HomePage,
    remote: RemotePage,
    /// Whether each side's bytes are the newest, when it has any.
    newest: [Option<bool>; 2],
    processors: [Processor; 2],
    /// Messages on their way to each side.
    inbox: [Vec<Sent>; 2],
}

#[derive(Clone, Copy, PartialEq)]
enum Delivery {
    InOrder,
    AnyOrder,
}

impl World {
    fn start() -> Self {
        Self {
            home: HomePage::default(),
            remote: RemotePage::default(),
            newest: [Some(true), None],
            processors: [Processor::Idle; 2],
            inbox: [Vec::new(), Vec::new()],
        }
    }

    fn access(&self, side: usize) -> Access {
        if side == HOME {
            self.home.local
        } else {
            self.remote.local
        }
    }

    fn event(&self, side: usize, event: Event, bytes: Option<bool>) -> Result<Self, String> {
        let said = |violation: Violation| violation.to_string();
        let mut next = self.clone();
        let actions = if side == HOME {
            let (page, actions) = self.home.step(event).map_err(said)?;
            next.home = page;
            actions
        } else {
            let (page, actions) = self.remote.step(event).map_err(said)?;
            next.remote = page;
            actions
        };
        for action in actions {
            next.act(side, action, bytes)?;
        }
        Ok(next)
    }

    fn act(&mut self, side: usize, action: Action, bytes: Option<bool>) -> Result<(), String> {
        match action {
            Action::Install(_) => self.newest[side] = Some(bytes.ok_or("installed no bytes")?),
            Action::Send(message) => {
                let fresh = match message.carries_page() {
                    true => self.newest[side].ok_or("sent bytes it does not have")?,
                    false => true,
                };
                self.inbox[1 - side].push((message, fresh));
            }
            Action::Drop => self.newest[side] = None,
            Action::Wake => {
                if let Processor::Waits(want) = self.processors[side] {
                    self.processors[side] = Processor::Retries(want);
                }
            }
            Action::Protect | Action::Unprotect | Action::StartHold => {}
        }
        Ok(())
    }

    fn touch(&self, side: usize, want: Want) -> Result<Self, String> {
        if !self.access(side).allows(want) {
            let mut waiting = self.clone();
            waiting.processors[side] = Processor::Waits(want);
            return waiting.event(side, Event::Fault(want), None);
        }
        let mut next = self.clone();
        next.processors[side] = Processor::Idle;
        if want == Want::Write {
            next.newest = next.newest.map(|copy| copy.map(|_| false));
            next.newest[side] = Some(true);
            for (_, fresh) in next.inbox.iter_mut().flatten() {
                *fresh = false;
            }
        }
        Ok(next)
    }

    fn check(&self) -> Result<(), String> {
        for side in SIDES {
            if self.access(side) != Access::Invalid && self.newest[side] != Some(true) {
                return Err(format!("side {side} may read old bytes"));
            }
        }
        let both = SIDES.map(|side| self.access(side));
        if both.contains(&Access::Exclusive) && !both.contains(&Access::Invalid) {
            return Err("a writable copy is not the only one".into());
        }
        Ok(())
    }

    fn next(&self, delivery: Delivery) -> Result<Vec<Self>, String> {
        let mut all = Vec::new();
        for side in SIDES {
            match self.processors[side] {
                Processor::Idle => {
                    all.push(self.touch(side, Want::Read)?);
                    all.push(self.touch(side, Want::Write)?);
                }
                Processor::Retries(want) => all.push(self.touch(side, want)?),
                Processor::Waits(_) => {}
            }
            let deliverable = match delivery {
                Delivery::InOrder => self.inbox[side].len().min(1),
                Delivery::AnyOrder => self.inbox[side].len(),
            };
            for at in 0..deliverable {
                let mut rest = self.clone();
                let (message, fresh) = rest.inbox[side].remove(at);
                all.push(rest.event(side, Event::Received(message), Some(fresh))?);
            }
            all.push(self.event(side, Event::Evict, None)?);
        }
        if self.home.held() {
            all.push(self.event(HOME, Event::HoldOver, None)?);
        }
        if self.remote.held() {
            all.push(self.event(REMOTE, Event::HoldOver, None)?);
        }
        Ok(all)
    }

    fn waits(&self, side: usize) -> bool {
        self.processors[side] != Processor::Idle
    }
}

struct Explored {
    states: Vec<World>,
    before: Vec<Vec<usize>>,
}

fn explore(delivery: Delivery) -> Result<Explored, String> {
    let mut seen = HashMap::from([(World::start(), 0)]);
    let mut explored = Explored { states: vec![World::start()], before: vec![Vec::new()] };
    let mut queue = VecDeque::from([0]);
    while let Some(at) = queue.pop_front() {
        let world = explored.states[at].clone();
        world.check().map_err(|why| format!("{why}: {world:?}"))?;
        for next in world.next(delivery).map_err(|why| format!("{why}: {world:?}"))? {
            let to = *seen.entry(next.clone()).or_insert_with(|| {
                explored.states.push(next);
                explored.before.push(Vec::new());
                queue.push_back(explored.states.len() - 1);
                explored.states.len() - 1
            });
            explored.before[to].push(at);
        }
    }
    Ok(explored)
}

fn can_reach(explored: &Explored, goal: impl Fn(&World) -> bool) -> Vec<bool> {
    let mut reaches: Vec<bool> = explored.states.iter().map(goal).collect();
    let mut queue: VecDeque<usize> = (0..reaches.len()).filter(|&at| reaches[at]).collect();
    while let Some(at) = queue.pop_front() {
        for &before in &explored.before[at] {
            if !reaches[before] {
                reaches[before] = true;
                queue.push_back(before);
            }
        }
    }
    reaches
}

#[test]
fn every_reachable_state_is_coherent_and_nobody_waits_forever() {
    let explored = explore(Delivery::InOrder).expect("a coherent protocol");
    println!("visited {} states", explored.states.len());
    for side in SIDES {
        let served = can_reach(&explored, |world| !world.waits(side));
        if let Some(stuck) = served.iter().position(|served| !served) {
            panic!("side {side} waits forever: {:?}", explored.states[stuck]);
        }
    }
}

#[test]
fn the_checker_finds_the_fault_when_messages_overtake_each_other() {
    let found = explore(Delivery::AnyOrder);
    assert!(found.is_err(), "messages out of order must break the protocol");
}
