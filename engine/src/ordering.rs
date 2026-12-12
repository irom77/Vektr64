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
            cont: vec![0; CONT_SIZE].into_boxed_slice(),
        }
    }

    pub fn clear(&mut self) {
        self.killers = [[None; 2]; MAX_PLY];
        self.history.iter_mut().flatten().flatten().for_each(|c| *c = 0);
        self.cont.fill(0);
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
    pub fn on_cutoff(&mut self, board: &Board, mv: Move, ply: usize, depth: u32, p: &Params, cont: Option<[PieceTo; 2]>) {
        if is_capture(board, mv) || mv.promotion.is_some() {
            return;
        }
        if ply < MAX_PLY && self.killers[ply][0] != Some(mv) {
            self.killers[ply][1] = self.killers[ply][0];
            self.killers[ply][0] = Some(mv);
        }
        let cell = &mut self.history[board.side_to_move() as usize][mv.from as usize][mv.to as usize];
        *cell = (*cell + (depth * depth) as i32).min(p.history_max);
        if let Some(keys) = cont {
            let (piece, _) = piece_to(board, mv);
            for prev in keys.into_iter().flatten() {
                let cell = &mut self.cont[cont_index(prev, piece, mv.to)];
                *cell = (*cell + (depth * depth) as i32).min(p.history_max);
            }
        }
    }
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
        h.on_cutoff(&board, mv, 0, 3, &Params::default(), cont);
        assert!(h.cont.iter().any(|&c| c != 0));
        h.clear();
        assert!(h.cont.iter().all(|&c| c == 0));
    }
}
