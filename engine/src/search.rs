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

const MAX_MOVES: usize = 256;
const NO_MOVE: Move = Move { from: Square::A1, to: Square::A1, promotion: None };

/// Fixed-capacity move list with a score per move, picked best-first.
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

pub struct Searcher {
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
            stop: Arc::new(AtomicBool::new(false)),
            halt: Arc::new(AtomicBool::new(false)),
            nodes: 0,
            published: Arc::new(AtomicU64::new(0)),
            helper: 0,
            start: Instant::now(),
            hard_ms: None,
            ponder: None,
            node_limit: None,
            root_depth: 0,
            aborted: false,
            pv: (0..=MAX_PLY).map(|_| Vec::with_capacity(MAX_PLY)).collect(),
            tt,
            history: History::new(),
            lmr_table: lmr_table(&Params::default()),
            params: Params::default(),
            accs: vec![blank; MAX_PLY + 1],
            evals: [None; MAX_PLY + 1],
            stack: [None; MAX_PLY + 1],
            excluded: [None; MAX_PLY + 1],
            net,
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
    }

    /// Searches `pos`, calling `on_iter` with the result and elapsed
    /// milliseconds after each completed depth.
    pub fn search(
        &mut self,
        pos: &mut Position,
        limits: &Limits,
        on_iter: &mut dyn FnMut(&SearchResult, u64),
    ) -> SearchResult {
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
        if pos.legal_moves().is_empty() {
            return result;
        }

        let max_depth = limits.depth.unwrap_or(MAX_PLY as u32 - 1).clamp(1, MAX_PLY as u32 - 1);
        for depth in 1..=max_depth {
            if self.helper % 2 == 1 && depth > 1 && depth % 2 == 0 {
                continue;
            }
            self.root_depth = depth;
            let score = if self.params.aspiration != 0
                && depth as i32 >= self.params.asp_min_depth
                && result.score.abs() < MATE - MAX_PLY as i32
            {
                self.aspirate(pos, depth, result.score)
            } else {
                self.negamax(pos, depth as i32, 0, -INF, INF, false)
            };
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
            on_iter(&result, elapsed);
            if let (Some(soft), Some(counted)) = (limits.soft_ms, self.counted_ms()) {
                if counted >= soft {
                    break;
                }
            }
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

    fn negamax(&mut self, pos: &mut Position, mut depth: i32, ply: usize, mut alpha: i32, beta: i32, null_ok: bool) -> i32 {
        self.pv[ply].clear();
        // Inside the search any earlier occurrence of a position counts as a draw,
        // including occurrences from the game itself. Scores then depend only on
        // whether a position has been seen, not on how often, so an entry stored
        // during an earlier move's search cannot hide a repetition that has since
        // become a real threefold.
        if ply > 0 && pos.is_draw(usize::MAX) {
            return 0;
        }
        if ply >= MAX_PLY - 1 {
            return self.eval(ply, &pos.board);
        }
        let in_check = !pos.board.checkers().is_empty();
        if in_check {
            depth += 1;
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
            if ply > 0 && self.excluded[ply].is_none() && entry.depth as i32 >= depth {
                let usable = match entry.bound {
                    Bound::Exact => true,
                    Bound::Lower => entry.score >= beta,
                    Bound::Upper => entry.score <= alpha,
                };
                if usable {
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
        {
            depth -= 1;
        }

        let pv_node = beta - alpha > 1;
        let wants_eval = self.params.rfp != 0
            || self.params.lmp != 0
            || self.params.futility != 0
            || self.params.razoring != 0
            || self.params.probcut != 0;
        self.evals[ply] = if in_check || !wants_eval { None } else { Some(self.eval(ply, &board)) };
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
                if eval - self.params.rfp_margin * (depth - improving) >= beta {
                    return eval;
                }
            }
        }

        // Razoring: so far below alpha that only a capture sequence could save the node.
        if self.params.razoring != 0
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
        {
            let reduction = self.params.null_base + depth / self.params.null_depth_div;
            if pos.play_null() {
                let (head, tail) = self.accs.split_at_mut(ply + 1);
                tail[0] = head[ply].clone();
                self.stack[ply + 1] = None;
                let score = -self.negamax(pos, depth - 1 - reduction, ply + 1, -beta, -beta + 1, false);
                pos.undo_to(board.clone());
                if self.aborted {
                    return 0;
                }
                if score >= beta {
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
                    pos.play(mv);
                    self.tt.prefetch(pos.board.hash());
                    self.push(ply, &board, &pos.board);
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
                }
            }
        }

        let cont = (self.params.cont_hist != 0)
            .then(|| [self.stack[ply], if ply > 0 { self.stack[ply - 1] } else { None }]);
        let mut list = MoveList::new();
        board.generate_moves(|moves| {
            for mv in moves {
                list.push(mv, self.history.score(&board, mv, tt_move, ply, self.params.see != 0, cont));
            }
            false
        });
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
            if self.excluded[ply] == Some(mv) {
                continue;
            }
            let quiet = mv.promotion.is_none() && !is_capture(&board, mv);
            pos.play(mv);
            if quiet {
                // Checks are never skipped: quiescence does not search quiet checks.
                if self.params.lmp != 0
                    && !pv_node
                    && !in_check
                    && ply > 0
                    && depth <= self.params.lmp_max_depth
                    && best > -MATE_BOUND
                    && quiets_searched >= (self.params.lmp_base + depth * depth) / (2 - improving)
                    && pos.board.checkers().is_empty()
                {
                    pos.undo_to(board.clone());
                    continue;
                }
                // A move futility prunes does not count towards late move pruning.
                if self.params.futility != 0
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
                    continue;
                }
                quiets_searched += 1;
            }
            // The child probes this slot first; the accumulator update hides the memory wait.
            self.tt.prefetch(pos.board.hash());
            self.push(ply, &board, &pos.board);
            self.stack[ply + 1] = Some(piece_to(&board, mv));
            let new_depth = if ext != 0 && Some(mv) == tt_move { depth } else { depth - 1 };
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
                if r > 0 && self.history.is_killer(ply, mv) {
                    r -= 1;
                }
                if r > 0 {
                    score = -self.negamax(pos, new_depth - r, ply + 1, -alpha - 1, -alpha, true);
                    reduced = true;
                }
            }
            if !reduced || (score > alpha && !self.aborted) {
                score = if self.params.pvs != 0 && i > 0 {
                    // Later moves are expected to fail low: try the null window first.
                    let s = -self.negamax(pos, new_depth, ply + 1, -alpha - 1, -alpha, true);
                    if s > alpha && s < beta && !self.aborted {
                        -self.negamax(pos, new_depth, ply + 1, -beta, -alpha, true)
                    } else {
                        s
                    }
                } else {
                    -self.negamax(pos, new_depth, ply + 1, -beta, -alpha, true)
                };
            }
            pos.undo_to(board.clone());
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
                        let tried = &tried[..n_tried];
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
            self.tt.store(hash, ply, Entry { mv: best_move, score: best, depth: depth.min(255) as u8, bound });
        }
        best
    }

    /// Resolves captures so the static evaluation is only trusted in quiet positions.
    fn quiescence(&mut self, pos: &mut Position, ply: usize, mut alpha: i32, beta: i32) -> i32 {
        self.pv[ply].clear();
        self.nodes += 1;
        if self.should_abort() {
            return 0;
        }
        if ply >= MAX_PLY - 1 {
            return self.eval(ply, &pos.board);
        }

        let board = pos.board.clone();
        let in_check = !board.checkers().is_empty();
        let mut best = -INF;
        if !in_check {
            best = self.eval(ply, &board);
            if best >= beta {
                return best;
            }
            alpha = alpha.max(best);
        }

        let mut list = MoveList::new();
        let use_see = self.params.see != 0;
        let mut any_legal = false;
        board.generate_moves(|moves| {
            for mv in moves {
                any_legal = true;
                let capture = is_capture(&board, mv);
                let queening = mv.promotion == Some(Piece::Queen);
                if capture && !in_check && use_see && see(&board, mv) < 0 {
                    continue;
                }
                if in_check || capture || queening {
                    let score = if capture { 1000 + capture_score(&board, mv) } else { 0 };
                    list.push(mv, score + if queening { 500 } else { 0 });
                }
            }
            false
        });
        if in_check && !any_legal {
            return -(MATE - ply as i32);
        }

        for i in 0..list.len {
            let mv = list.pick(i);
            pos.play(mv);
            self.push(ply, &board, &pos.board);
            let score = -self.quiescence(pos, ply + 1, -beta, -alpha);
            pos.undo_to(board.clone());
            if self.aborted {
                return 0;
            }
            if score > best {
                best = score;
                if score > alpha {
                    alpha = score;
                    if score >= beta {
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
