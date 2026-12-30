//! Move ordering: which moves to try first so cutoffs come early.

use cozy_chess::{Board, Color, Move, Piece, Square};

use crate::params::Params;
use crate::search::is_capture;
use crate::see::see;
use crate::MAX_PLY;

const TT_MOVE: i32 = 1_000_000;
const CAPTURE: i32 = 100_000;
const QUEEN_PROMOTION: i32 = 90_000;
const KILLER: [i32; 2] = [80_000, 79_000];

/// A piece (`0..12`, Black's after White's) and the square it moved to.
pub type PieceTo = Option<(usize, Square)>;

/// The mover of `mv` before it is played, with its destination.
pub fn piece_to(board: &Board, mv: Move) -> (usize, Square) {
    let piece = board.piece_on(mv.from).unwrap_or(Piece::Pawn) as usize;
    let offset = if board.side_to_move() == Color::Black { 6 } else { 0 };
    (piece + offset, mv.to)
}

/// Index of `[prev piece][prev to][piece][to]` in the flat continuation table.
fn cont_index(prev: (usize, Square), piece: usize, to: Square) -> usize {
    ((prev.0 * 64 + prev.1 as usize) * 12 + piece) * 64 + to as usize
}

const CONT_SIZE: usize = 12 * 64 * 12 * 64;

/// What earlier parts of the search learned about quiet moves.
pub struct History {
    /// Two quiet moves per ply that recently caused a cutoff there.
    killers: [[Option<Move>; 2]; MAX_PLY],
    /// Cutoff counts by side to move, from-square and to-square.
    history: Box<[[[i32; 64]; 64]; 2]>,
    /// Cutoff counts by an earlier move's piece and square, then this move's piece and square.
    cont: Box<[i32]>,
    captures: Box<[i32]>,
}

impl Default for History {
    fn default() -> Self {
        History::new()
    }
}

impl History {
    pub fn new() -> History {
        History {
            killers: [[None; 2]; MAX_PLY],
            history: Box::new([[[0; 64]; 64]; 2]),
            captures: vec![0; 12 * 64 * 6].into_boxed_slice(),
            cont: vec![0; CONT_SIZE].into_boxed_slice(),
        }
    }

    pub fn clear(&mut self) {
        self.killers = [[None; 2]; MAX_PLY];
        self.history.iter_mut().flatten().flatten().for_each(|c| *c = 0);
        self.cont.fill(0);
        self.captures.fill(0);
    }

    /// Higher is searched earlier: table move, captures by most valuable victim
    /// and least valuable attacker, queen promotions, killers, then history. With
    /// `use_see` a capture that loses material by exchange goes after the quiet moves.
    pub fn score(&self, board: &Board, mv: Move, tt_move: Option<Move>, ply: usize, use_see: bool, cont: Option<[PieceTo; 2]>) -> i32 {
        if tt_move == Some(mv) {
            return TT_MOVE;
        }
        let queening = if mv.promotion == Some(Piece::Queen) { QUEEN_PROMOTION } else { 0 };
        if is_capture(board, mv) {
            if use_see {
                let gain = see(board, mv);
                if gain < 0 {
                    return -100_000 + gain;
                }
            }
            let victim = board.piece_on(mv.to).unwrap_or(Piece::Pawn) as i32;
            let attacker = board.piece_on(mv.from).unwrap_or(Piece::Pawn) as i32;
            return CAPTURE + queening + victim * 8 - attacker;
        }
        if queening != 0 {
            return queening;
        }
        if ply < MAX_PLY {
            for (slot, bonus) in self.killers[ply].iter().zip(KILLER) {
                if *slot == Some(mv) {
                    return bonus;
                }
            }
        }
        let h = self.history[board.side_to_move() as usize][mv.from as usize][mv.to as usize];
        let Some(keys) = cont else { return h };
        let (piece, _) = piece_to(board, mv);
        let ch = |key: PieceTo| key.map_or(0, |prev| self.cont[cont_index(prev, piece, mv.to)]);
        (h + ch(keys[0]) + ch(keys[1])) / 3
    }

    /// Whether `mv` is one of the killers stored for `ply`.
    pub fn is_killer(&self, ply: usize, mv: Move) -> bool {
        ply < MAX_PLY && self.killers[ply].contains(&Some(mv))
    }

    /// Records a move that caused a beta cutoff. Only quiet moves are remembered.
    ///
    /// `tried` holds the quiet moves searched before `mv` at this node, which failed to cut off.
    /// With the `history_malus` switch on they lose what `mv` gains, and every update pulls the
    /// value towards zero in proportion to its size, so values stay within `±history_max`.
    /// With it off, `tried` is ignored and `mv` gains depth², capped at `history_max`.
    pub fn on_cutoff(
        &mut self,
        board: &Board,
        mv: Move,
        tried: &[Move],
        ply: usize,
        depth: u32,
        p: &Params,
        cont: Option<[PieceTo; 2]>,
    ) {
        if is_capture(board, mv) || mv.promotion.is_some() {
            return;
        }
        if ply < MAX_PLY && self.killers[ply][0] != Some(mv) {
            self.killers[ply][1] = self.killers[ply][0];
            self.killers[ply][0] = Some(mv);
        }
        let bonus = (depth * depth) as i32;
        if p.history_malus == 0 {
            let cell = &mut self.history[board.side_to_move() as usize][mv.from as usize][mv.to as usize];
            *cell = (*cell + bonus).min(p.history_max);
            if let Some(keys) = cont {
                let (piece, _) = piece_to(board, mv);
                for prev in keys.into_iter().flatten() {
                    let cell = &mut self.cont[cont_index(prev, piece, mv.to)];
                    *cell = (*cell + bonus).min(p.history_max);
                }
            }
            return;
        }
        let bonus = bonus.min(p.history_max);
        self.update(board, mv, bonus, p.history_max, cont);
        for &failed in tried {
            self.update(board, failed, -bonus, p.history_max, cont);
        }
    }

    /// Moves the history (and, with `cont`, continuation history) of quiet `mv` by `delta`,
    /// pulled towards zero: `h += delta - h * |delta| / max`.
    fn update(&mut self, board: &Board, mv: Move, delta: i32, max: i32, cont: Option<[PieceTo; 2]>) {
        let cell = &mut self.history[board.side_to_move() as usize][mv.from as usize][mv.to as usize];
        *cell = gravity(*cell, delta, max);
        if let Some(keys) = cont {
            let (piece, _) = piece_to(board, mv);
            for prev in keys.into_iter().flatten() {
                let cell = &mut self.cont[cont_index(prev, piece, mv.to)];
                *cell = gravity(*cell, delta, max);
            }
        }
    }
}

/// `value` moved by `delta` and pulled towards zero by `value * |delta| / max`; stays within
/// `±max` when it starts there and `|delta| <= max`.
fn gravity(value: i32, delta: i32, max: i32) -> i32 {
    let pulled = value as i64 - value as i64 * delta.abs() as i64 / max as i64;
    (pulled + delta as i64).clamp(-(max as i64), max as i64) as i32
}

#[cfg(test)]
mod tests {
    use super::*;
    use cozy_chess::Square;

    #[test]
    fn clear_zeroes_the_continuation_table() {
        let mut h = History::new();
        let board = Board::default();
        let mv: Move = "e2e4".parse().unwrap();
        let cont = Some([Some((0, Square::E4)), None]);
        h.on_cutoff(&board, mv, &[], 0, 3, &Params::default(), cont);
        assert!(h.cont.iter().any(|&c| c != 0));
        h.clear();
        assert!(h.cont.iter().all(|&c| c == 0));
    }

    fn with_malus(on: i32) -> Params {
        let mut p = Params::default();
        p.history_malus = on;
        p
    }

    /// The quiet-move part of the ordering score: no table move, no killers at ply 5.
    fn quiet_score(h: &History, board: &Board, mv: &str) -> i32 {
        h.score(board, mv.parse().unwrap(), None, 5, false, None)
    }

    #[test]
    fn malus_puts_a_tried_move_below_an_untried_one() {
        let mut h = History::new();
        let board = Board::default();
        let tried: Move = "d2d4".parse().unwrap();
        h.on_cutoff(&board, "e2e4".parse().unwrap(), &[tried], 0, 3, &with_malus(1), None);
        let (cut, untried, failed) =
            (quiet_score(&h, &board, "e2e4"), quiet_score(&h, &board, "g1f3"), quiet_score(&h, &board, "d2d4"));
        assert!(cut > untried && untried > failed, "{cut} {untried} {failed}");
    }

    #[test]
    fn without_the_switch_tried_moves_are_left_alone() {
        let mut h = History::new();
        let board = Board::default();
        let tried: Move = "d2d4".parse().unwrap();
        h.on_cutoff(&board, "e2e4".parse().unwrap(), &[tried], 0, 3, &with_malus(0), None);
        assert_eq!(quiet_score(&h, &board, "d2d4"), 0);
        assert_eq!(quiet_score(&h, &board, "e2e4"), 9);
    }

    #[test]
    fn malus_also_lowers_the_continuation_history() {
        let mut h = History::new();
        let board = Board::default();
        let cont = Some([Some((0, Square::E4)), None]);
        let tried: Move = "d2d4".parse().unwrap();
        h.on_cutoff(&board, "e2e4".parse().unwrap(), &[tried], 0, 3, &with_malus(1), cont);
        assert!(h.cont.iter().any(|&c| c > 0));
        assert!(h.cont.iter().any(|&c| c < 0));
    }

    #[test]
    fn gravity_keeps_values_within_the_cap() {
        let max = 70_000;
        let (mut up, mut down) = (0, 0);
        for _ in 0..100_000 {
            up = gravity(up, 400, max);
            down = gravity(down, -400, max);
        }
        assert!(up <= max && up > max * 9 / 10, "{up}");
        assert!(down >= -max && down < -max * 9 / 10, "{down}");
        assert_eq!(gravity(max, max, max), max);
        assert_eq!(gravity(-max, -max, max), -max);
    }
}

fn capture_index(b: &Board, m: Move) -> usize {
    (piece_to(b,m).0 * 64 + m.to as usize) * 6 + b.piece_on(m.to).unwrap_or(Piece::Pawn) as usize
}

impl History {
    pub(crate) fn break_tie(&self, b: &Board, m: Move, score: i32) -> i32 {
        // Twice the maximum history plus one fits below the primary score stride.
        score * 1024 + if is_capture(b,m) { self.captures[capture_index(b,m)] } else { 0 }
    }

    pub(crate) fn capture_cutoff(&mut self, b: &Board, m: Move, earlier: &[Move], depth: i32, limit: i32) {
        let bonus = (depth * depth).min(limit);
        let winner = capture_index(b,m);
        for &failed in earlier {
            if is_capture(b,failed) {
                let idx = capture_index(b,failed);
                if idx != winner {
                    self.captures[idx] = gravity(self.captures[idx], -bonus, limit);
                }
            }
        }
        self.captures[winner] = gravity(self.captures[winner], bonus, limit);
    }

    pub(crate) fn adjust_lmr(&self, b: &Board, m: Move, r: i32, depth: i32, threshold: i32) -> i32 {
        let h = self.history[b.side_to_move() as usize][m.from as usize][m.to as usize];
        if h >= threshold && r > 0 { r - 1 }
        else if h <= -threshold && r + 1 < depth { r + 1 }
        else { r }
    }
}
