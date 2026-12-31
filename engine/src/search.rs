//! Iterative-deepening alpha-beta search with quiescence.

use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Arc;
use std::time::Instant;

use cozy_chess::{Board, Move, Piece, Square};

use crate::nnue::{Accumulator, Network};
use crate::ordering::{piece_to, History, PieceTo};
use crate::params::Params;
use crate::position::Position;
use crate::see::see;
use crate::tt::{Bound, Entry, TT};
use crate::{INF, MATE, MAX_PLY};

/// Shared between the GUI side and a search that started on the opponent's time: the search
/// ignores its clock until `hit`, then counts time from that moment.
#[derive(Debug)]
pub struct Ponder {
    start: Instant,
    pondering: AtomicBool,
    hit_ms: AtomicU64,
}

impl Ponder {
    pub fn new() -> Ponder {
        Ponder { start: Instant::now(), pondering: AtomicBool::new(true), hit_ms: AtomicU64::new(0) }
    }

    /// The opponent played the expected move: records the time since `new` and ends pondering.
    pub fn hit(&self) {
        self.hit_ms.store(self.start.elapsed().as_millis() as u64, Ordering::Relaxed);
        self.pondering.store(false, Ordering::Release);
    }

    pub fn is_pondering(&self) -> bool {
        self.pondering.load(Ordering::Acquire)
    }

    /// Milliseconds since `new`: the clock `hit_ms` is measured on.
    pub fn elapsed_ms(&self) -> u64 {
        self.start.elapsed().as_millis() as u64
    }

    pub fn hit_ms(&self) -> u64 {
        self.hit_ms.load(Ordering::Relaxed)
    }
}

impl Default for Ponder {
    fn default() -> Ponder {
        Ponder::new()
    }
}

/// What ends a search. Every field that is `None` places no limit.
#[derive(Clone, Debug, Default)]
pub struct Limits {
    /// Stop after completing this depth.
    pub depth: Option<u32>,
    /// Abort once this many nodes are searched.
    pub nodes: Option<u64>,
    /// Do not start a new iteration after this many milliseconds.
    pub soft_ms: Option<u64>,
    /// Abort mid-search after this many milliseconds.
    pub hard_ms: Option<u64>,
    /// Set for a `go ponder` search: the clock is ignored until it is hit.
    pub ponder: Option<Arc<Ponder>>,
}

impl Limits {
    pub fn depth(d: u32) -> Limits {
        Limits { depth: Some(d), ..Limits::default() }
    }

    pub fn infinite() -> Limits {
        Limits::default()
    }
}

#[derive(Clone, Debug)]
pub struct SearchResult {
    /// `None` only when the position has no legal moves.
    pub best_move: Option<Move>,
    pub score: i32,
    /// Last fully completed depth.
    pub depth: u32,
    pub nodes: u64,
    pub pv: Vec<Move>,
}

#[cfg(feature = "search-trace")]
#[path = "capture_horizon.rs"]
mod capture_horizon;
#[cfg(feature = "search-trace")]
#[path = "quiet_checks.rs"]
mod quiet_checks;
#[cfg(feature = "search-trace")]
#[path = "search_trace.rs"]
mod search_trace;
#[cfg(feature = "search-trace")]
#[path = "defense_trace.rs"]
mod defense_trace;
#[cfg(feature = "search-trace")]
#[path = "verify_reply.rs"]
mod verify_reply;

// Diagnostic vetoes are absent from the normal build.
macro_rules! bypass {
    ($s:expr, $pos:expr, $ply:expr, $kind:ident, $start:expr) => {{
        #[cfg(feature = "search-trace")]
        { $s.bypass($pos, $ply, search_trace::Action::$kind, $start) }
        #[cfg(not(feature = "search-trace"))]
        { false }
    }};
}

// Arguments (including formatting and additional evaluations) vanish from ordinary builds.
macro_rules! event {
    ($active:ident, $($arg:tt)*) => {
        #[cfg(feature = "search-trace")]
        if $active { println!($($arg)*); }
    };
}

const MAX_MOVES: usize = 256;
const NO_MOVE: Move = Move { from: Square::A1, to: Square::A1, promotion: None };

/// Fixed-capacity move list with a score per move, picked best-first.
#[cfg_attr(feature = "search-trace", derive(Clone))]
pub(crate) struct MoveList {
    moves: [Move; MAX_MOVES],
    scores: [i32; MAX_MOVES],
    len: usize,
}

impl MoveList {
    fn new() -> MoveList {
        MoveList { moves: [NO_MOVE; MAX_MOVES], scores: [0; MAX_MOVES], len: 0 }
    }

    fn push(&mut self, mv: Move, score: i32) {
        self.moves[self.len] = mv;
        self.scores[self.len] = score;
        self.len += 1;
    }

    /// Moves the best remaining move into slot `i` and returns it.
    fn pick(&mut self, i: usize) -> Move {
        let mut best = i;
        for j in i + 1..self.len {
            if self.scores[j] > self.scores[best] {
                best = j;
            }
        }
        self.moves.swap(i, best);
        self.scores.swap(i, best);
        self.moves[i]
    }
}

/// True for a move that takes a piece, including en passant.
pub(crate) fn is_capture(board: &Board, mv: Move) -> bool {
    if board.colors(!board.side_to_move()).has(mv.to) {
        return true;
    }
    // A pawn changing file onto an empty square is an en passant capture.
    board.piece_on(mv.from) == Some(Piece::Pawn) && mv.from.file() != mv.to.file()
}

/// True when the side to move has a piece other than king and pawns.
fn has_piece(board: &Board) -> bool {
    let own = board.colors(board.side_to_move());
    !(own & !(board.pieces(Piece::Pawn) | board.pieces(Piece::King))).is_empty()
}

/// Most valuable victim first, least valuable attacker as the tie-break.
fn capture_score(board: &Board, mv: Move) -> i32 {
    let victim = board.piece_on(mv.to).unwrap_or(Piece::Pawn) as i32;
    let attacker = board.piece_on(mv.from).unwrap_or(Piece::Pawn) as i32;
    victim * 8 - attacker
}

/// `floor(base + ln(depth) * ln(move number) / div)` clamped to `0..=depth - 2`.
fn lmr_table(p: &Params) -> Box<[[u8; 64]; 64]> {
    let mut table = Box::new([[0u8; 64]; 64]);
    let (base, div) = (p.lmr_base as f64 / 100.0, p.lmr_div as f64 / 100.0);
    for depth in 1..64usize {
        for number in 1..64usize {
            let r = (base + (depth as f64).ln() * (number as f64).ln() / div).floor();
            table[depth][number] = r.clamp(0.0, (depth as f64 - 2.0).max(0.0)) as u8;
        }
    }
    table
}

/// Scores at or beyond this are mate scores; pruning rules that trust a margin stay off near them.
const MATE_BOUND: i32 = MATE - MAX_PLY as i32;

fn material(b: &Board, minimum: i32) -> bool {
    let us = b.side_to_move();
    if (b.colors(!us) & b.pieces(Piece::Queen)).is_empty() {
        return false;
    }
    let mut lead = 0;
    for (piece, value) in [
        (Piece::Pawn, 1),
        (Piece::Knight, 3),
        (Piece::Bishop, 3),
        (Piece::Rook, 5),
        (Piece::Queen, 9),
    ] {
        let pieces = b.pieces(piece);
        lead +=
            value * ((pieces & b.colors(us)).len() as i32 - (pieces & b.colors(!us)).len() as i32);
    }
    lead >= minimum
}


fn pawn_index(b: &Board) -> usize {
    let pawns = b.pieces(Piece::Pawn);
    let white = (pawns & b.colors(cozy_chess::Color::White)).0;
    let black = pawns.0 ^ white;
    let hash = white.wrapping_mul(0x9e3779b97f4a7c15) ^ black.wrapping_mul(0xd6e8feb86659fd93);
    ((hash >> 50) as usize) * 2 + b.side_to_move() as usize
}

pub struct Searcher {
    corrections: Box<[i32]>,
    #[cfg(feature = "search-trace")]
    trace: Option<search_trace::Trace>,
    stop: Arc<AtomicBool>,
    /// A second stop flag owned by a pool, which uses it to end helpers without touching `stop`.
    halt: Arc<AtomicBool>,
    nodes: u64,
    /// `nodes` as seen from other threads: published every 2048 nodes and when a search ends.
    published: Arc<AtomicU64>,
    /// 0 for the main searcher; helpers in a pool diversify by id.
    helper: usize,
    start: Instant,
    hard_ms: Option<u64>,
    ponder: Option<Arc<Ponder>>,
    node_limit: Option<u64>,
    adaptive: Option<crate::time::Adaptive>,
    root_depth: u32,
    aborted: bool,
    pv: Vec<Vec<Move>>,
    tt: Arc<TT>,
    history: History,
    params: Params,
    /// Reductions indexed `[depth][move number]`, rebuilt when `lmr_base` or `lmr_div` changes.
    lmr_table: Box<[[u8; 64]; 64]>,
    net: Arc<Network>,
    /// One accumulator per ply, allocated once; `accs[ply]` matches the position at `ply`.
    accs: Vec<Accumulator>,
    /// Static evaluation of the node at each ply on the current path; `None` when in check or
    /// when no technique that reads it is on.
    evals: [Option<i32>; MAX_PLY + 1],
    /// The piece and destination of the move that led to each ply; `None` at the root and after
    /// a null move.
    stack: [PieceTo; MAX_PLY + 1],
    /// The move a singular verification search skips at each ply; `None` outside one.
    excluded: [Option<Move>; MAX_PLY + 1],
}

impl Searcher {
    pub fn new(hash_mb: usize) -> Searcher {
        Searcher::with_table(Arc::new(TT::new(hash_mb)))
    }

    /// A searcher that shares `tt` with whoever else holds it.
    pub fn with_table(tt: Arc<TT>) -> Searcher {
        let net = Network::embedded();
        let blank = Accumulator::refresh(&net, &Board::default());
        Searcher {
            #[cfg(feature = "search-trace")]
            trace: None,
            stop: Arc::new(AtomicBool::new(false)),
            halt: Arc::new(AtomicBool::new(false)),
            nodes: 0,
            published: Arc::new(AtomicU64::new(0)),
            helper: 0,
            start: Instant::now(),
            hard_ms: None,
            ponder: None,
            node_limit: None,
            adaptive: None,
            root_depth: 0,
            aborted: false,
            pv: (0..=MAX_PLY).map(|_| Vec::with_capacity(MAX_PLY)).collect(),
            tt,
            history: History::new(),
            corrections: vec![0; 32768].into_boxed_slice(),
            lmr_table: lmr_table(&Params::default()),
            params: Params::default(),
            accs: vec![blank; MAX_PLY + 1],
            evals: [None; MAX_PLY + 1],
            stack: [None; MAX_PLY + 1],
            excluded: [None; MAX_PLY + 1],
            net,
        }
    }

    /// Offline probes use a fresh searcher so no clock, node limit or history carries over.
    pub fn diagnostic_scores(net: Arc<Network>, pos: &mut Position) -> (i32, i32) {
        let mut probe = Self::new(1);
        probe.set_network(net);
        probe.accs[0] = Accumulator::refresh(&probe.net, &pos.board);
        let raw = probe.eval(0, &pos.board);
        let quiet = probe.quiescence(pos, 0, -INF, INF);
        (raw, quiet)
    }

    /// Trace an exact full-window quiescence line using an isolated offline searcher.
    pub fn endpoint_probe(net: Arc<Network>) -> impl FnMut(&mut Position) -> (i32, i32, Vec<Move>) {
        let mut probe = Self::new(1);
        probe.set_network(net);
        move |pos| {
            probe.accs[0] = Accumulator::refresh(&probe.net, &pos.board);
            let raw = probe.eval(0, &pos.board);
            let quiet = probe.qsearch::<true>(pos, 0, -INF, INF);
            (raw, quiet, probe.pv[0].clone())
        }
    }

    /// The transposition table this searcher reads and writes.
    pub fn table(&self) -> Arc<TT> {
        self.tt.clone()
    }

    /// The search parameters in force.
    pub fn params(&self) -> &Params {
        &self.params
    }

    /// Sets a search parameter by name (clamped to its range). False for an unknown name.
    pub fn set_param(&mut self, name: &str, value: i32) -> bool {
        let known = self.params.set(name, value);
        if known && matches!(name.to_lowercase().as_str(), "lmr_base" | "lmr_div") {
            self.lmr_table = lmr_table(&self.params);
        }
        known
    }

    /// Evaluates with `net` from the next search on.
    pub fn set_network(&mut self, net: Arc<Network>) {
        self.net = net;
    }

    fn king_restore(&self, board: &Board, mv: Move, ply: usize, alpha: i32) -> bool {
        self.params.king_retry != 0 && !self.aborted && alpha.abs() <= self.params.king_window
            && self.excluded[ply].is_none() && board.piece_on(mv.from) == Some(Piece::King)
            && material(board, self.params.king_lead)
    }

    fn corrected(&self, board: &Board, raw: i32) -> i32 {
        if self.params.corr_hist == 0 { return raw; }
        (raw + self.corrections[pawn_index(board)] / 32).clamp(1-MATE_BOUND, MATE_BOUND-1)
    }

    /// Static evaluation of the position at `ply`, from the side to move's view.
    fn eval(&self, ply: usize, board: &Board) -> i32 {
        let score = self.net.evaluate(&self.accs[ply], board.side_to_move());
        debug_assert_eq!(score, self.net.evaluate_board(board), "incremental accumulator diverged at ply {ply}");
        score
    }

    /// Derives the accumulator at `ply + 1` from the one at `ply`.
    fn push(&mut self, ply: usize, before: &Board, after: &Board) {
        let (head, tail) = self.accs.split_at_mut(ply + 1);
        tail[0].update_from(&head[ply], &self.net, before, after);
    }

    /// Setting this flag ends the running search. The caller clears it before
    /// starting the next one.
    pub fn stop_flag(&self) -> Arc<AtomicBool> {
        self.stop.clone()
    }

    /// Shares `flag` as this searcher's stop flag, so one store ends several searchers.
    pub fn set_stop_flag(&mut self, flag: Arc<AtomicBool>) {
        self.stop = flag;
    }

    /// Also ends the search when `flag` is set; the setter, not the searcher, clears it.
    pub fn set_halt_flag(&mut self, flag: Arc<AtomicBool>) {
        self.halt = flag;
    }

    /// Marks this searcher as helper `id` of a pool (0 = main). Odd helpers skip every
    /// other iteration after the first, so helpers do not all search the same depths.
    pub fn set_helper(&mut self, id: usize) {
        self.helper = id;
    }

    /// This searcher's node count, published at least every 2048 nodes and at the end of `search`.
    pub fn node_counter(&self) -> Arc<AtomicU64> {
        self.published.clone()
    }

    /// Forgets everything learned from earlier positions.
    pub fn new_game(&mut self) {
        self.tt.clear();
        self.history.clear();
        self.corrections.fill(0);
    }

    /// Searches `pos`, calling `on_iter` with the result and elapsed
    /// milliseconds after each completed depth.
    pub fn search(
        &mut self,
        pos: &mut Position,
        limits: &Limits,
        on_iter: &mut dyn FnMut(&SearchResult, u64),
    ) -> SearchResult {
        #[cfg(feature = "search-trace")]
        self.reset_trace_counts();
        self.start = Instant::now();
        if self.helper == 0 {
            self.tt.new_search();
        }
        self.nodes = 0;
        self.published.store(0, Ordering::Relaxed);
        self.aborted = false;
        self.hard_ms = limits.hard_ms;
        self.ponder = limits.ponder.clone();
        self.node_limit = limits.nodes;

        self.accs[0] = Accumulator::refresh(&self.net, &pos.board);
        self.stack[0] = None;
        let in_check = !pos.board.checkers().is_empty();
        let mut result = SearchResult {
            best_move: None,
            score: if in_check { -MATE } else { 0 },
            depth: 0,
            nodes: 0,
            pv: Vec::new(),
        };
        self.adaptive = crate::time::enabled(&self.params, limits, self.helper).then(Default::default);
        let legal = pos.legal_moves().len();
        let mut factor = 1.;
        if legal == 0 {
            return result;
        }

        let max_depth = limits.depth.unwrap_or(MAX_PLY as u32 - 1).clamp(1, MAX_PLY as u32 - 1);
        for depth in 1..=max_depth {
            if self.helper % 2 == 1 && depth > 1 && depth % 2 == 0 {
                continue;
            }
            self.root_depth = depth;
            if let Some(a) = &mut self.adaptive { a.work.clear(); }
            let score = if self.params.aspiration != 0
                && depth as i32 >= self.params.asp_min_depth
                && result.score.abs() < MATE - MAX_PLY as i32
            {
                self.aspirate(pos, depth, result.score)
            } else {
                self.negamax(pos, depth as i32, 0, -INF, INF, false)
            };
            #[cfg(feature = "search-trace")]
            self.trace_totals();
            if self.aborted {
                break;
            }
            result = SearchResult {
                best_move: self.pv[0].first().copied(),
                score,
                depth,
                nodes: self.nodes,
                pv: self.pv[0].clone(),
            };
            let elapsed = self.start.elapsed().as_millis() as u64;
            if let (Some(a), Some(best)) = (&mut self.adaptive, result.best_move) {
                factor = a.finish(&self.params, depth, best, score, legal == 1);
            }
            on_iter(&result, elapsed);
            if let (Some(soft), Some(counted)) = (limits.soft_ms, self.counted_ms()) {
                let soft = if self.adaptive.is_some() {
                    crate::time::scaled(soft, limits.hard_ms.unwrap(), factor)
                } else { soft };
                if counted >= soft {
                    break;
                }
            }
        }
        if self.adaptive.is_some() && std::env::var_os("VEKTR_CALIBRATE").is_some() {
            println!("info string scale {factor}");
        }
        result.nodes = self.nodes;
        self.published.store(self.nodes, Ordering::Relaxed);
        result
    }

    /// Searches the root around `prev`, widening the failed bound and trying
    /// again until the score lies strictly inside the window. Only a result
    /// inside the window leaves `self.pv[0]` trustworthy; an abort returns early.
    fn aspirate(&mut self, pos: &mut Position, depth: u32, prev: i32) -> i32 {
        let mut w = self.params.asp_window;
        let mut alpha = (prev - w).max(-INF);
        let mut beta = (prev + w).min(INF);
        loop {
            let score = self.negamax(pos, depth as i32, 0, alpha, beta, false);
            if self.aborted || (score > alpha && score < beta) {
                return score;
            }
            let wide = w * 2 > 1000;
            if score <= alpha {
                alpha = if wide { -INF } else { (alpha - w).max(-INF) };
            } else {
                beta = if wide { INF } else { (beta + w).min(INF) };
            }
            w *= 2;
        }
    }

    /// Milliseconds that count against the clock: none while pondering, then the time since
    /// the ponder hit.
    fn counted_ms(&self) -> Option<u64> {
        match &self.ponder {
            None => Some(self.start.elapsed().as_millis() as u64),
            Some(p) if p.is_pondering() => None,
            // Both times come from the Ponder's own start, so the hit and now share a clock.
            Some(p) => Some(p.elapsed_ms().saturating_sub(p.hit_ms())),
        }
    }

    /// Polls the limits. The first iteration is never interrupted, so a search
    /// always has a move to return.
    fn should_abort(&mut self) -> bool {
        if self.nodes & 2047 == 0 {
            self.published.store(self.nodes, Ordering::Relaxed);
        }
        if self.aborted {
            return true;
        }
        if self.root_depth > 1 && self.nodes & 2047 == 0 {
            let out_of_time = self
                .hard_ms
                .is_some_and(|hard| self.counted_ms().is_some_and(|counted| counted >= hard));
            let out_of_nodes = self.node_limit.is_some_and(|limit| self.nodes >= limit);
            if out_of_time || out_of_nodes || self.stop.load(Ordering::Relaxed) || self.halt.load(Ordering::Relaxed) {
                self.aborted = true;
            }
        }
        self.aborted
    }

    #[inline(always)]
    fn negamax(&mut self, pos: &mut Position, depth: i32, ply: usize, alpha: i32, beta: i32, null_ok: bool) -> i32 {
        #[cfg(feature = "search-trace")]
        let start = self.nodes;
        #[cfg(feature = "search-trace")]
        let active = self.enter(pos, ply, Some(depth), alpha, beta);
        let score = self.negamax_body(pos, depth, ply, alpha, beta, null_ok);
        #[cfg(feature = "search-trace")]
        if active { self.leave(score, alpha, beta); }
        #[cfg(feature = "search-trace")]
        if depth <= 2 && beta == alpha + 1 && alpha.abs() <= 250 && score <= alpha {
            return self.retry_quiet(pos, ply, (alpha,beta), start, score);
        }
        score
    }

    fn negamax_body(&mut self, pos: &mut Position, mut depth: i32, ply: usize, mut alpha: i32, beta: i32, null_ok: bool) -> i32 {
        #[cfg(feature = "search-trace")]
        let parent_start = self.nodes;
        self.pv[ply].clear();
        #[cfg(feature = "search-trace")]
        let active = self.watching(pos, ply);
        // Inside the search any earlier occurrence of a position counts as a draw,
        // including occurrences from the game itself. Scores then depend only on
        // whether a position has been seen, not on how often, so an entry stored
        // during an earlier move's search cannot hide a repetition that has since
        // become a real threefold.
        if ply > 0 && pos.is_draw(usize::MAX) {
            event!(active, "stop draw");
            return 0;
        }
        if ply >= MAX_PLY - 1 {
            event!(active, "stop ply_limit");
            return self.eval(ply, &pos.board);
        }
        #[cfg(feature = "search-trace")]
        if let Some(score) = self.defense_reference(pos, ply) {
            self.nodes += 1;
            if self.should_abort() { return 0; }
            return score;
        }
        let in_check = !pos.board.checkers().is_empty();
        if in_check {
            depth += 1;
            event!(active, "check_extension {depth}");
        }
        if depth <= 0 {
            return self.quiescence(pos, ply, alpha, beta);
        }
        self.nodes += 1;
        if self.should_abort() {
            return 0;
        }

        let board = pos.board.clone();
        let hash = board.hash();
        let mut tt_move = None;
        let tt_entry = self.tt.probe(hash, ply);
        if let Some(entry) = tt_entry {
            tt_move = entry.mv;
            event!(active, "tt {} {:?} {} {}", entry.depth, entry.bound, entry.score,
                entry.mv.map_or("-".into(), |m| pos.move_to_uci(m)));
            if ply > 0 && self.excluded[ply].is_none() && entry.depth as i32 >= depth {
                let usable = match entry.bound {
                    Bound::Exact => true,
                    Bound::Lower => entry.score >= beta,
                    Bound::Upper => entry.score <= alpha,
                };
                if usable && !bypass!(self, pos, ply, Table, self.nodes - 1) {
                    event!(active, "stop tt");
                    return entry.score;
                }
            }
        }

        // Internal iterative reduction: no table move to try first, so search shallower.
        if self.params.iir != 0
            && ply > 0
            && self.excluded[ply].is_none()
            && tt_move.is_none()
            && depth >= self.params.iir_min_depth
            && !bypass!(self, pos, ply, Internal, self.nodes - 1)
        {
            depth -= 1;
            event!(active, "iir {depth}");
        }

        #[cfg(feature = "search-trace")]
        let verifying = self.verifying(ply);
        #[cfg(not(feature = "search-trace"))]
        let verifying = false;
        let pv_node = beta - alpha > 1;
        let wants_eval = self.params.rfp != 0
            || self.params.lmp != 0
            || self.params.futility != 0
            || self.params.razoring != 0
            || self.params.probcut != 0 || self.params.corr_hist != 0;
        let raw = if in_check || !wants_eval { None } else { Some(self.eval(ply, &board)) };
        self.evals[ply] = raw.map(|v| self.corrected(&board, v));
        let improving = match (ply >= 2, self.evals[ply], if ply >= 2 { self.evals[ply - 2] } else { None }) {
            (true, Some(now), Some(before)) => (now > before) as i32,
            _ => 0,
        };
        let mate_window = alpha.abs() >= MATE_BOUND || beta.abs() >= MATE_BOUND;

        if self.params.rfp != 0
            && !pv_node
            && !in_check
            && ply > 0
            && self.excluded[ply].is_none()
            && !mate_window
            && depth <= self.params.rfp_max_depth
        {
            if let Some(eval) = self.evals[ply] {
                if eval - self.params.rfp_margin * (depth - improving) >= beta
                    && !bypass!(self, pos, ply, Futility, self.nodes - 1) {
                    event!(active, "stop reverse_futility");
                    return eval;
                }
            }
        }

        // Razoring: so far below alpha that only a capture sequence could save the node.
        if !verifying && self.params.razoring != 0
            && !pv_node
            && !in_check
            && ply > 0
            && self.excluded[ply].is_none()
            && !mate_window
            && depth <= self.params.razor_max_depth
        {
            if let Some(eval) = self.evals[ply] {
                if eval + self.params.razor_margin * depth <= alpha {
                    let q = self.quiescence(pos, ply, alpha, alpha + 1);
                    if self.aborted {
                        return 0;
                    }
                    if q <= alpha {
                        event!(active, "stop razor");
                        return q;
                    }
                }
            }
        }

        if self.params.null_move != 0
            && null_ok
            && !in_check
            && ply > 0
            && self.excluded[ply].is_none()
            && depth >= self.params.null_min_depth
            && beta.abs() < MATE - MAX_PLY as i32
            && self.evals[ply].unwrap_or_else(|| self.eval(ply, &board)) >= beta
            && has_piece(&board)
            && !bypass!(self, pos, ply, Null, self.nodes - 1)
        {
            let reduction = self.params.null_base + depth / self.params.null_depth_div;
            if pos.play_null() {
                #[cfg(feature = "search-trace")]
                self.trace_edge(ply, None);
                let (head, tail) = self.accs.split_at_mut(ply + 1);
                tail[0] = head[ply].clone();
                #[cfg(feature = "search-trace")]
                if let Some(t) = &mut self.trace { t.extend[ply + 1] = false; }
                self.stack[ply + 1] = None;
                let score = -self.negamax(pos, depth - 1 - reduction, ply + 1, -beta, -beta + 1, false);
                pos.undo_to(board.clone());
                if self.aborted {
                    return 0;
                }
                if score >= beta {
                    event!(active, "stop null");
                    return if score.abs() >= MATE - MAX_PLY as i32 { beta } else { score };
                }
            }
        }

        // ProbCut: a capture that still beats beta by a margin after a shallow search
        // will very likely beat beta at full depth.
        if self.params.probcut != 0
            && !pv_node
            && !in_check
            && ply > 0
            && self.excluded[ply].is_none()
            && !mate_window
            && depth >= self.params.pc_min_depth
            && beta + self.params.pc_margin < MATE_BOUND
        {
            let pb = beta + self.params.pc_margin;
            let known_low = tt_entry.is_some_and(|e| {
                e.depth as i32 >= depth - 3 && e.score < pb && e.bound != Bound::Lower
            });
            if !known_low {
                let mut caps = MoveList::new();
                board.generate_moves(|moves| {
                    for mv in moves {
                        let queen_promo = mv.promotion == Some(Piece::Queen);
                        if (is_capture(&board, mv) || queen_promo) && see(&board, mv) >= 0 {
                            caps.push(mv, capture_score(&board, mv));
                        }
                    }
                    false
                });
                for i in 0..caps.len {
                    let mv = caps.pick(i);
                    #[cfg(feature = "search-trace")]
                    self.trace_edge(ply, Some(mv));
                    pos.play(mv);
                    self.tt.prefetch(pos.board.hash());
                    self.push(ply, &board, &pos.board);
                    #[cfg(feature = "search-trace")]
                    self.capture_context(ply + 1, &board, mv, &pos.board);
                    self.stack[ply + 1] = Some(piece_to(&board, mv));
                    let mut s = -self.quiescence(pos, ply + 1, -pb, -pb + 1);
                    if s >= pb && !self.aborted && depth - 4 > 0 {
                        s = -self.negamax(pos, depth - 4, ply + 1, -pb, -pb + 1, true);
                    }
                    pos.undo_to(board.clone());
                    if self.aborted {
                        return 0;
                    }
                    if s >= pb {
                        event!(active, "stop probcut");
                        return s;
                    }
                }
            }
        }

        // Singular extension: if every move but the table move fails well below the table score,
        // the table move is the only good one and gets an extra ply.
        let mut ext = 0;
        if self.params.singular != 0
            && ply > 0
            && !in_check
            && self.excluded[ply].is_none()
            && depth >= self.params.se_min_depth
            && ply < 2 * self.root_depth as usize
        {
            if let (Some(entry), Some(tt_mv)) = (tt_entry, tt_move) {
                if entry.bound != Bound::Upper
                    && entry.depth as i32 >= depth - 3
                    && entry.score.abs() < MATE_BOUND
                {
                    let sb = entry.score - self.params.se_margin * depth;
                    self.excluded[ply] = Some(tt_mv);
                    let s = self.negamax(pos, (depth - 1) / 2, ply, sb - 1, sb, false);
                    self.excluded[ply] = None;
                    // The verification's line is not this node's line.
                    self.pv[ply].clear();
                    if self.aborted {
                        return 0;
                    }
                    ext = (s < sb) as i32;
                    event!(active, "singular {s} {sb} {ext}");
                }
            }
        }

        let cont = (self.params.cont_hist != 0)
            .then(|| [self.stack[ply], if ply > 0 { self.stack[ply - 1] } else { None }]);
        let mut list = MoveList::new();
        board.generate_moves(|moves| {
            for mv in moves {
                let score = self.history.score(&board, mv, tt_move, ply, self.params.see != 0, cont);
                let score = if self.params.capt_hist != 0 {
                    self.history.break_tie(&board, mv, score)
                } else { score };
                list.push(mv, score);
            }
            false
        });
        #[cfg(feature = "search-trace")]
        if active { self.trace_order(pos, ply, &list); }
        event!(active, "generated {}", list.len);
        if list.len == 0 {
            if self.excluded[ply].is_some() {
                return alpha;
            }
            return if in_check { -(MATE - ply as i32) } else { 0 };
        }

        let alpha_start = alpha;
        let mut best_move = None;
        let mut best = -INF;
        let mut quiets_searched = 0;
        // Quiet moves searched here that did not cut off, for the history malus.
        let mut tried = [Move { from: Square::A1, to: Square::A1, promotion: None }; 64];
        let mut n_tried = 0;
        for i in 0..list.len {
            let mv = list.pick(i);
            event!(active, "pick {} {} {} {alpha}", i + 1, pos.move_to_uci(mv), self.nodes);
            if self.excluded[ply] == Some(mv) {
                event!(active, "skip excluded");
                continue;
            }
            let quiet = mv.promotion.is_none() && !is_capture(&board, mv);
            #[cfg(feature = "search-trace")]
            self.trace_edge(ply, Some(mv));
            pos.play(mv);
            #[cfg(feature = "search-trace")]
            let hit = self.defense_hit(pos, ply + 1);
            #[cfg(feature = "search-trace")]
            let protected = verifying || hit.is_some_and(|h| h.protect());
            #[cfg(not(feature = "search-trace"))]
            let protected = false;
            if quiet {
                // Checks are never skipped: quiescence does not search quiet checks.
                if self.params.lmp != 0 && !protected
                    && !pv_node
                    && !in_check
                    && ply > 0
                    && depth <= self.params.lmp_max_depth
                    && best > -MATE_BOUND
                    && quiets_searched >= (self.params.lmp_base + depth * depth) / (2 - improving)
                    && pos.board.checkers().is_empty()
                {
                    pos.undo_to(board.clone());
                    event!(active, "skip lmp");
                    continue;
                }
                // A move futility prunes does not count towards late move pruning.
                if self.params.futility != 0 && !protected
                    && !pv_node
                    && !in_check
                    && ply > 0
                    && depth <= self.params.fut_max_depth
                    && best > -MATE_BOUND
                    && pos.board.checkers().is_empty()
                    && self.evals[ply].is_some_and(|eval| {
                        eval + self.params.fut_base + self.params.fut_margin * depth <= alpha
                    })
                {
                    pos.undo_to(board.clone());
                    event!(active, "skip futility");
                    continue;
                }
                quiets_searched += 1;
            }
            // The child probes this slot first; the accumulator update hides the memory wait.
            self.tt.prefetch(pos.board.hash());
            self.push(ply, &board, &pos.board);
            #[cfg(feature = "search-trace")]
            self.capture_context(ply + 1, &board, mv, &pos.board);
            self.stack[ply + 1] = Some(piece_to(&board, mv));
            let new_depth = if ext != 0 && Some(mv) == tt_move { depth } else { depth - 1 };
            event!(active, "request {new_depth} {}", new_depth - depth + 1);
            #[cfg(feature = "search-trace")]
            let trial = if active { self.begin_trial(parent_start, ply, mv) } else { None };
            #[cfg(feature = "search-trace")]
            let new_depth = new_depth + trial.map_or(0, |t| t.extra) + hit.map_or(0, |h| h.extra());
            #[cfg(feature = "search-trace")]
            let wide = trial.is_some_and(|t| t.wide) || hit.is_some_and(|h| h.wide());
            #[cfg(not(feature = "search-trace"))]
            let wide = false;
            let before_move = self.nodes;
            let mut reduced = false;
            let mut score = 0;
            if self.params.lmr != 0
                && depth >= self.params.lmr_min_depth
                && i as i32 >= self.params.lmr_min_moves
                && !in_check
                && quiet
                && pos.board.checkers().is_empty()
            {
                let mut r = self.lmr_table[(depth as usize).min(63)][i.min(63)] as i32;
                if self.params.hist_lmr != 0 {
                    r = self.history.adjust_lmr(&board, mv, r, new_depth, self.params.hist_threshold);
                }
                if r > 0 && self.history.is_killer(ply, mv) {
                    r -= 1;
                }
                #[cfg(feature = "search-trace")]
                if r > 0 && self.protect_quiet(ply, pv_node, alpha) {
                    r = 0;
                }
                if r > 0 && !bypass!(self, pos, ply + 1, Reduction, self.nodes) {
                    #[cfg(feature = "search-trace")]
                    let reduced_start = self.nodes;
                    score = -self.negamax(pos, new_depth - r, ply + 1, -alpha - 1, -alpha, true);
                    event!(active, "lmr {r} {score} {} {}", self.nodes, self.aborted);
                    reduced = !(score <= alpha && self.king_restore(&board, mv, ply, alpha));
                    #[cfg(feature = "search-trace")]
                    if score <= alpha && self.retry_king(pos, &board, mv, ply, reduced_start, alpha) {
                        reduced = false;
                        event!(active, "restore");
                    }
                }
            }
            if !reduced || (score > alpha && !self.aborted) {
                #[cfg(feature = "search-trace")]
                if active && reduced { println!("restore"); }
                score = if self.params.pvs != 0 && i > 0 && !wide {
                    // Later moves are expected to fail low: try the null window first.
                    let s = -self.negamax(pos, new_depth, ply + 1, -alpha - 1, -alpha, true);
                    event!(active, "scout {s} {} {}", self.nodes, self.aborted);
                    if s > alpha && s < beta && !self.aborted {
                        event!(active, "research");
                        -self.negamax(pos, new_depth, ply + 1, -beta, -alpha, true)
                    } else {
                        s
                    }
                } else {
                    -self.negamax(pos, new_depth, ply + 1, -beta, -alpha, true)
                };
            }
            if ply == 0 {
                if let Some(a) = &mut self.adaptive { a.record(mv, self.nodes - before_move); }
            }
            pos.undo_to(board.clone());
            #[cfg(feature = "search-trace")]
            if let Some(h) = hit { self.defense_result(h, i + 1, new_depth, alpha, beta, score); }
            #[cfg(feature = "search-trace")]
            if trial.is_some() { self.end_trial(mv, score); }
            event!(active, "result {score} {} {}", self.nodes, self.aborted);
            if self.aborted {
                return 0;
            }
            if score > best {
                best = score;
                if score > alpha {
                    alpha = score;
                    let (head, tail) = self.pv.split_at_mut(ply + 1);
                    let line = &mut head[ply];
                    line.clear();
                    line.push(mv);
                    line.extend_from_slice(&tail[0]);
                    best_move = Some(mv);
                    if score >= beta {
                        event!(active, "stop beta");
                        let tried = &tried[..n_tried];
                        if self.params.capt_hist != 0 && is_capture(&board, mv) {
                            self.history.capture_cutoff(&board, mv, &list.moves[..i], depth, self.params.capt_limit);
                        }
                        self.history.on_cutoff(&board, mv, tried, ply, depth as u32, &self.params, cont);
                        break;
                    }
                }
            }
            if quiet && n_tried < tried.len() {
                tried[n_tried] = mv;
                n_tried += 1;
            }
        }

        if best == -INF {
            // Only reachable in an excluded search that had no other move to try.
            debug_assert!(self.excluded[ply].is_some());
            return alpha;
        }
        let bound = if best >= beta {
            Bound::Lower
        } else if best > alpha_start {
            Bound::Exact
        } else {
            Bound::Upper
        };
        if self.excluded[ply].is_none() {
            if self.params.corr_hist != 0 && !self.aborted && best.abs() < MATE_BOUND
                && best_move.is_none_or(|m| m.promotion.is_none() && !is_capture(&board, m))
            {
                if let Some(raw) = raw {
                    let adjusted = self.corrected(&board, raw);
                    if bound == Bound::Exact || (bound == Bound::Lower && best > adjusted)
                        || (bound == Bound::Upper && best < adjusted)
                    {
                        let cell = &mut self.corrections[pawn_index(&board)];
                        let limit = self.params.corr_limit;
                        let target = (best - raw).clamp(-limit, limit) * 32;
                        *cell += (target - *cell) * depth.clamp(1, 16) / 32;
                    }
                }
            }
            let entry = Entry { mv: best_move, score: best, depth: depth.min(255) as u8, bound };
            self.tt.store(hash, ply, entry);
            #[cfg(feature = "search-trace")]
            if active { self.trace_store(pos, ply, entry); }
        }
        best
    }

    /// Resolves captures so the static evaluation is only trusted in quiet positions.
    fn quiescence(&mut self, pos: &mut Position, ply: usize, alpha: i32, beta: i32) -> i32 {
        self.qsearch::<false>(pos, ply, alpha, beta)
    }

    #[inline(always)]
    fn qsearch<const TRACE: bool>(&mut self, pos: &mut Position, ply: usize, alpha: i32, beta: i32) -> i32 {
        #[cfg(feature = "search-trace")]
        let active = self.enter(pos, ply, None, alpha, beta);
        #[cfg(feature = "search-trace")]
        self.q_level(true);
        let score = self.qsearch_body::<TRACE>(pos, ply, alpha, beta);
        #[cfg(feature = "search-trace")]
        self.q_level(false);
        #[cfg(feature = "search-trace")]
        if active { self.leave(score, alpha, beta); }
        score
    }

    fn qsearch_body<const TRACE: bool>(
        &mut self,
        pos: &mut Position,
        ply: usize,
        mut alpha: i32,
        beta: i32,
    ) -> i32 {
        self.pv[ply].clear();
        #[cfg(feature = "search-trace")]
        let active = self.watching(pos, ply);
        self.nodes += 1;
        if self.should_abort() {
            return 0;
        }
        if ply >= MAX_PLY - 1 {
            event!(active, "stop ply_limit");
            return self.eval(ply, &pos.board);
        }

        let board = pos.board.clone();
        let in_check = !board.checkers().is_empty();
        #[cfg(feature = "search-trace")]
        if let Some(mv) = self.quiet_mate(&board) {
            event!(active, "stop quiet_mate {}", pos.move_to_uci(mv));
            if TRACE { self.pv[ply].push(mv); }
            return MATE - (ply as i32 + 1);
        }
        #[cfg(feature = "search-trace")]
        let full = self.extend_entry(ply);
        #[cfg(not(feature = "search-trace"))]
        let full = false;
        let mut best = -INF;
        if !in_check && !full {
            best = self.corrected(&board, self.eval(ply, &board));
            if best >= beta {
                event!(active, "stop stand_pat");
                return best;
            }
            alpha = alpha.max(best);
        }

        let mut list = MoveList::new();
        let use_see = !full && self.params.see != 0;
        #[cfg(feature = "search-trace")]
        let checks = self.entry_checks(&board, in_check);
        let mut any_legal = false;
        board.generate_moves(|moves| {
            for mv in moves {
                any_legal = true;
                let capture = is_capture(&board, mv);
                let queening = mv.promotion == Some(Piece::Queen);
                if capture && !in_check && use_see && see(&board, mv) < 0 {
                event!(active, "see {}", pos.move_to_uci(mv));
                    continue;
                }
                if full || in_check || capture || queening {
                    let score = if capture { 1000 + capture_score(&board, mv) } else { 0 };
                    list.push(mv, score + if queening { 500 } else { 0 });
                } else {
                    #[cfg(feature = "search-trace")]
                    if checks.as_ref().is_some_and(|filter| filter.accepts(&board, mv)) {
                        list.push(mv, -1);
                        self.record_check();
                        continue;
                    }
                    event!(active, "omitted {}", pos.move_to_uci(mv));
                }
            }
            false
        });
        event!(active, "generated {}", list.len);
        if full && !in_check && !any_legal { return 0; }
        if in_check && !any_legal {
            event!(active, "stop mate");
            return -(MATE - ply as i32);
        }

        for i in 0..list.len {
            let mv = list.pick(i);
            event!(active, "pick {} {} {} {alpha}", i + 1, pos.move_to_uci(mv), self.nodes);
            #[cfg(feature = "search-trace")]
            self.trace_edge(ply, Some(mv));
            pos.play(mv);
            self.push(ply, &board, &pos.board);
            let score = if full && pos.is_draw(usize::MAX) {
                self.pv[ply + 1].clear();
                0
            } else {
                -self.qsearch::<TRACE>(pos, ply + 1, -beta, -alpha)
            };
            event!(active, "result {score} {} {}", self.nodes, self.aborted);
            pos.undo_to(board.clone());
            if self.aborted {
                return 0;
            }
            if score > best {
                best = score;
                if score > alpha {
                    if TRACE {
                        let (head, tail) = self.pv.split_at_mut(ply + 1);
                        head[ply].clear();
                        head[ply].push(mv);
                        head[ply].extend_from_slice(&tail[0]);
                    }
                    alpha = score;
                    if score >= beta {
                        event!(active, "stop beta");
                        break;
                    }
                }
            }
        }
        best
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_excluded_search_with_no_other_move_returns_alpha() {
        let mut pos = Position::from_fen("k7/p1K4p/P7/7P/8/8/8/8 b - - 0 1").unwrap();
        let moves = pos.legal_moves();
        assert_eq!(moves.len(), 1);
        assert!(pos.board.checkers().is_empty());
        let only = moves[0];
        assert_eq!(pos.move_to_uci(only), "h7h6");

        let mut s = Searcher::new(1);
        assert!(s.set_param("singular", 1));
        s.accs[0] = Accumulator::refresh(&s.net, &pos.board);
        s.accs[1] = Accumulator::refresh(&s.net, &pos.board);
        s.excluded[1] = Some(only);
        assert_eq!(s.negamax(&mut pos, 4, 1, -50, -49, false), -50);
    }
}

#[cfg(test)]
mod offline_tests {
    use super::*;

    #[test]
    fn king_retry_requires_window_and_no_exclusion() {
        let b = Position::from_fen("4k3/4q3/8/8/8/8/4Q3/R3K3 w - - 0 1").unwrap().board;
        let m = "e1d1".parse().unwrap();
        let mut s = Searcher::new(1);
        assert!(!s.king_restore(&b,m,1,250));
        s.set_param("king_retry",1);
        assert!(s.king_restore(&b,m,1,250));
        assert!(!s.king_restore(&b,m,1,-251));
        s.excluded[1] = Some(m);
        assert!(!s.king_restore(&b,m,1,0));
    }

    #[test]
    fn correction_learns_and_resets() {
        let mut s = Searcher::new(1);
        s.set_param("corr_hist",1);
        let mut pos = Position::from_fen(crate::bench::POSITIONS[0]).unwrap();
        s.search(&mut pos,&Limits::depth(4), &mut |_,_| {});
        assert!(s.corrections.iter().any(|&v| v != 0));
        assert!(s.corrected(&pos.board,MATE) < MATE_BOUND);
        s.new_game();
        assert!(s.corrections.iter().all(|&v| v == 0));
    }

    #[test]
    fn capture_bonus_and_malus_preserve_primary_order() {
        let b = Position::from_fen("4k3/8/8/2p1p3/3P4/8/8/4K3 w - - 0 1").unwrap().board;
        let a = "d4c5".parse().unwrap();
        let z = "d4e5".parse().unwrap();
        let mut h = History::new();
        h.capture_cutoff(&b,a,&[z],32,511);
        assert!(h.break_tie(&b,a,0)>0 && h.break_tie(&b,z,0)<0);
        assert!(h.break_tie(&b,a,0)<h.break_tie(&b,z,1));
    }

    #[test]
    fn history_changes_reduction_one_ply() {
        let b = Board::default();
        let a = "e2e4".parse().unwrap();
        let z = "d2d4".parse().unwrap();
        let mut h = History::new();
        let mut p = Params::default();
        p.history_malus = 1;
        h.on_cutoff(&b,a,&[z],0,10,&p,None);
        assert_eq!(h.adjust_lmr(&b,a,2,5,64),1);
        assert_eq!(h.adjust_lmr(&b,z,2,5,64),3);
    }
}

#[cfg(test)]
mod adaptive_tests {
    use super::*;

    #[test]
    fn pondering_ignores_both_limits_until_hit() {
        let mut s = Searcher::new(1);
        s.set_param("adapt_time", 1);
        let hit = Arc::new(Ponder::new());
        let l = Limits { soft_ms: Some(1), hard_ms: Some(2), ponder: Some(hit.clone()), ..Limits::default() };
        let r = s.search(&mut Position::startpos(), &l, &mut |r, _| {
            if r.depth == 1 { std::thread::sleep(std::time::Duration::from_millis(5)); }
            if r.depth == 5 { hit.hit(); }
        });
        assert!(r.depth >= 5);
    }

    #[test]
    fn retries_and_special_positions() {
        let mut a = crate::time::Adaptive::default();
        let moves = Position::startpos().legal_moves();
        let p = Params::default();
        a.record(moves[0], 20);
        a.record(moves[1], 50);
        a.record(moves[0], 30);
        assert_eq!(a.share(moves[0]), 0.5);
        assert_eq!(a.finish(&p, 1, moves[0], 0, false), 1.);
        assert_eq!(a.finish(&p, 7, moves[0], -MATE + 2, false), 1.);
        assert_eq!(a.finish(&p, 8, moves[0], 0, true), p.adapt_min as f64 / 100.);
    }
}
