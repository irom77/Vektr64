//! Lazy SMP: several searchers explore one position over a shared transposition table.

use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Arc;

use crate::nnue::Network;
use crate::params::{self, Params};
use crate::position::Position;
use crate::search::{Limits, SearchResult, Searcher};
use crate::tt::TT;
use cozy_chess::Move;

const MAX_THREADS: usize = 64;

/// A main searcher plus helpers. Every member shares one table and one stop flag.
pub struct Pool {
    /// `members[0]` is the main searcher.
    members: Vec<Searcher>,
    tt: Arc<TT>,
    stop: Arc<AtomicBool>,
    /// Private to the pool: ends the helpers once the main searcher is done.
    halt: Arc<AtomicBool>,
    net: Arc<Network>,
}

impl Pool {
    pub fn new(hash_mb: usize) -> Pool {
        let mut pool = Pool {
            members: Vec::new(),
            tt: Arc::new(TT::new(hash_mb)),
            stop: Arc::new(AtomicBool::new(false)),
            halt: Arc::new(AtomicBool::new(false)),
            net: Network::embedded(),
        };
        pool.rebuild(1, &Params::default());
        pool
    }

    /// Replaces the members with `n` fresh searchers over the current table, with `params`
    /// and the current network.
    fn rebuild(&mut self, n: usize, params: &Params) {
        self.members = (0..n)
            .map(|id| {
                let mut s = Searcher::with_table(self.tt.clone());
                s.set_stop_flag(self.stop.clone());
                s.set_helper(id);
                if id > 0 {
                    s.set_halt_flag(self.halt.clone());
                }
                s.set_network(self.net.clone());
                for (name, ..) in params::spec() {
                    s.set_param(name, params.get(name).unwrap_or_default());
                }
                s
            })
            .collect();
    }

    pub fn set_threads(&mut self, n: usize) {
        let n = n.clamp(1, MAX_THREADS);
        if n != self.members.len() {
            let params = self.params().clone();
            self.rebuild(n, &params);
        }
    }

    pub fn threads(&self) -> usize {
        self.members.len()
    }

    /// Resizes the table, which empties it.
    pub fn set_hash(&mut self, mb: usize) {
        let params = self.params().clone();
        self.tt = Arc::new(TT::new(mb));
        self.rebuild(self.members.len(), &params);
    }

    /// Sets a search parameter on every member. False for an unknown name.
    pub fn set_param(&mut self, name: &str, value: i32) -> bool {
        let mut known = false;
        for s in &mut self.members {
            known = s.set_param(name, value);
        }
        known
    }

    pub fn params(&self) -> &Params {
        self.members[0].params()
    }

    pub fn set_network(&mut self, net: Arc<Network>) {
        for s in &mut self.members {
            s.set_network(net.clone());
        }
        self.net = net;
    }

    /// Call only between searches: the shared table is cleared.
    pub fn new_game(&mut self) {
        for s in &mut self.members {
            s.new_game();
        }
    }

    /// Setting this flag ends the running search on every member. The pool never writes it;
    /// the caller clears it before the next search.
    pub fn stop_flag(&self) -> Arc<AtomicBool> {
        self.stop.clone()
    }

    /// The move to ponder on after `result.best_move`: the second move of the principal
    /// variation, else the table's move for the position after the best move if it is legal
    /// there.
    pub fn ponder_move(&self, pos: &Position, result: &SearchResult) -> Option<Move> {
        let best = result.best_move?;
        if let Some(&reply) = result.pv.get(1) {
            return Some(reply);
        }
        let mut after = pos.clone();
        after.play(best);
        let reply = self.tt.probe(after.board.hash(), 0)?.mv?;
        after.board.is_legal(reply).then_some(reply)
    }

    /// Searches `pos` on every member. The main searcher obeys `limits`; helpers search
    /// until it finishes. Returns only after all helpers have joined. Node counts are
    /// summed over all members.
    pub fn search(
        &mut self,
        pos: &Position,
        limits: &Limits,
        on_iter: &mut dyn FnMut(&SearchResult, u64),
    ) -> SearchResult {
        let (main, helpers) = self.members.split_first_mut().expect("a pool has a main searcher");
        if helpers.is_empty() {
            return main.search(&mut pos.clone(), limits, on_iter);
        }
        let counters: Vec<Arc<AtomicU64>> = helpers.iter().map(|h| h.node_counter()).collect();
        // A helper resets its own counter only when its thread starts; clear them now so early
        // `info` lines never include the previous search's helper nodes.
        for c in &counters {
            c.store(0, Ordering::Relaxed);
        }
        let others = || counters.iter().map(|c| c.load(Ordering::Relaxed)).sum::<u64>();

        let result = std::thread::scope(|scope| {
            for helper in helpers.iter_mut() {
                let mut copy = pos.clone();
                scope.spawn(move || {
                    helper.search(&mut copy, &Limits::infinite(), &mut |_, _| {});
                });
            }
            let mut report = |r: &SearchResult, ms: u64| {
                let mut summed = r.clone();
                summed.nodes += others();
                on_iter(&summed, ms);
            };
            let result = main.search(&mut pos.clone(), limits, &mut report);
            // The scope joins the helpers on exit; this flag is what ends them.
            self.halt.store(true, Ordering::Relaxed);
            result
        });
        // Every helper has published its final count by now.
        self.halt.store(false, Ordering::Relaxed);
        SearchResult { nodes: result.nodes + others(), ..result }
    }
}
