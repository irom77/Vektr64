//! How long to think about one move.

use crate::params::Params;

/// The clock of the side to move, as the GUI reports it.
pub struct Clock {
    pub remaining_ms: i64,
    pub inc_ms: i64,
    pub moves_to_go: Option<u32>,
}

/// Returns `(soft_ms, hard_ms)`: no new search iteration starts after the soft
/// limit, and the search is cut off at the hard limit. Both are at least 1.
///
/// The target for a move is a `tm_divisor`th of the clock plus half the increment. An
/// iteration started just before the soft limit usually runs several times longer,
/// so the soft limit is `tm_soft_pct` of the target and the hard limit `tm_hard_pct`;
/// by default half and twice, so the average lands near the target and the clock
/// settles well above zero.
pub fn allocate(clock: &Clock, overhead_ms: i64, p: &Params) -> (u64, u64) {
    let usable = (clock.remaining_ms - overhead_ms).max(1);
    let divisor = clock.moves_to_go.map_or(p.tm_divisor, |m| m.clamp(2, p.tm_divisor as u32) as i32) as i64;
    let inc = clock.inc_ms.max(0);
    let target = (usable / divisor + inc / 2).min(usable / 3);
    let soft = (target * p.tm_soft_pct as i64 / 100).max(1);
    let hard = (target * p.tm_hard_pct as i64 / 100).min(usable / 2).max(soft);
    (soft as u64, hard as u64)
}

/// Limits for `go movetime`: use the whole time, less the overhead.
pub fn fixed(movetime_ms: i64, overhead_ms: i64) -> (u64, u64) {
    let t = (movetime_ms - overhead_ms).max(1) as u64;
    (t, t)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::search::Limits;

    #[test]
    fn factors_and_bounds() {
        let p = Params::default();
        let f = |share, held, drop| scale(&p, share, held, drop);
        assert!(f(0.8, 1, 0) < f(0.2, 1, 0));
        assert!(f(0.5, 4, 0) < f(0.5, 1, 0));
        assert!(f(0.5, 1, 50) > f(0.5, 1, 0));
        assert_eq!(f(0.5, 1, -50), f(0.5, 1, 0));
        assert_eq!(f(0., 1, 9999), p.adapt_max as f64 / 100.);
        assert_eq!(scaled(90, 100, 2.), 100);
    }

    #[test]
    fn clock_only_main_only() {
        let mut p = Params::default();
        p.adapt_time = 0;
        let mut l = Limits { soft_ms: Some(50), hard_ms: Some(100), ..Limits::default() };
        assert!(!enabled(&p, &l, 0));
        p.adapt_time = 1;
        assert!(enabled(&p, &l, 0));
        assert!(!enabled(&p, &l, 1));
        l.soft_ms = l.hard_ms;
        assert!(!enabled(&p, &l, 0));
    }
}

use crate::search::Limits;
use cozy_chess::Move;

pub(crate) fn enabled(p: &Params, l: &Limits, helper: usize) -> bool {
    // Fixed movetime always has equal limits.
    p.adapt_time != 0 && helper == 0 && l.depth.is_none() && l.nodes.is_none()
        && matches!((l.soft_ms, l.hard_ms), (Some(s), Some(h)) if s < h)
}

pub(crate) fn scaled(soft: u64, hard: u64, factor: f64) -> u64 {
    ((soft as f64 * factor).round() as u64).max(1).min(hard)
}

fn scale(p: &Params, share: f64, held: u32, drop: i32) -> f64 {
    let effort = 1. + (0.5 - share) * p.adapt_share as f64 / 100.;
    let stability = 1. + (3. - held.min(6) as f64) * p.adapt_hold as f64 / 100.;
    let trouble = 1. + drop.max(0) as f64 / p.adapt_drop as f64;
    (p.adapt_base as f64 / 100. * effort * stability * trouble)
        .clamp(p.adapt_min as f64 / 100., p.adapt_max as f64 / 100.)
}

#[derive(Default)]
pub(crate) struct Adaptive {
    // One entry per root search, including every aspiration retry.
    pub work: Vec<(Move, u64)>,
    best: Option<Move>,
    held: u32,
    scores: [Option<i32>; 2],
}

impl Adaptive {
    pub fn record(&mut self, mv: Move, nodes: u64) {
        self.work.push((mv, nodes));
    }

    pub fn share(&self, best: Move) -> f64 {
        let total: u64 = self.work.iter().map(|x| x.1).sum();
        let own: u64 = self.work.iter().filter(|x| x.0 == best).map(|x| x.1).sum();
        if total == 0 { 0.5 } else { own as f64 / total as f64 }
    }

    pub fn finish(&mut self, p: &Params, depth: u32, best: Move, score: i32, forced: bool) -> f64 {
        self.held = if self.best == Some(best) { self.held + 1 } else { 1 };
        self.best = Some(best);
        let normal = score.abs() < crate::MATE - crate::MAX_PLY as i32;
        let drop = self.scores.iter().flatten().max().map_or(0, |prev| prev - score);
        self.scores = [normal.then_some(score), self.scores[0]];
        if depth < p.adapt_depth as u32 { return 1.; }
        if forced { return p.adapt_min as f64 / 100.; }
        if !normal { return 1.; }
        scale(p, self.share(best), self.held, drop)
    }
}
