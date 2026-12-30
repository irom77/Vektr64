//! A2.6A.4. Only run on legal noncaptures outside check at quiescence entry.
use super::*;
use cozy_chess::{
    get_between_rays, get_bishop_moves, get_knight_moves, get_pawn_attacks, get_rook_moves,
    BitBoard,
};

#[derive(Clone, Copy)]
pub(super) enum Filter {
    All,
    Discovered,
    Double,
    Few,
    Safe,
}

pub(super) struct Candidates {
    filter: Filter,
    blockers: BitBoard,
    direct: [BitBoard; 6],
}

impl Candidates {
    pub(super) fn new(board: &Board, filter: Filter) -> Self {
        let us = board.side_to_move();
        let king = board.king(!us);
        let occ = board.occupied();
        let own = board.colors(us);
        let queens = board.pieces(Piece::Queen);
        let diagonal = board.pieces(Piece::Bishop) | queens;
        let straight = board.pieces(Piece::Rook) | queens;
        let sliders = own
            & ((get_bishop_moves(king, BitBoard::EMPTY) & diagonal)
                | (get_rook_moves(king, BitBoard::EMPTY) & straight));
        let mut blockers = BitBoard::EMPTY;
        for sq in sliders {
            let between = get_between_rays(king, sq) & occ;
            if between.len() == 1 {
                blockers |= between & own;
            }
        }
        let mut direct = [BitBoard::EMPTY; 6];
        if !matches!(filter, Filter::Discovered | Filter::Double) {
            direct[Piece::Pawn as usize] = get_pawn_attacks(king, !us);
            direct[Piece::Knight as usize] = get_knight_moves(king);
            direct[Piece::Bishop as usize] = get_bishop_moves(king, occ);
            direct[Piece::Rook as usize] = get_rook_moves(king, occ);
            direct[Piece::Queen as usize] =
                direct[Piece::Bishop as usize] | direct[Piece::Rook as usize];
        }
        Self {
            filter,
            blockers,
            direct,
        }
    }

    pub(super) fn accepts(&self, board: &Board, mv: Move) -> bool {
        // Cozy encodes castling as king to own rook. Always check that two-piece move.
        let castle = board.colors(board.side_to_move()).has(mv.to);
        let piece = mv
            .promotion
            .unwrap_or_else(|| board.piece_on(mv.from).unwrap());
        if !castle && !self.blockers.has(mv.from) && !self.direct[piece as usize].has(mv.to) {
            return false;
        }
        let mut child = board.clone();
        child.play_unchecked(mv);
        let checkers = child.checkers();
        if checkers.is_empty() {
            return false;
        }
        match self.filter {
            Filter::All => true,
            Filter::Discovered => !(checkers & !mv.to.bitboard()).is_empty() && !castle,
            Filter::Double => checkers.len() > 1,
            Filter::Few => {
                let mut count = 0;
                !child.generate_moves(|moves| {
                    count += moves.len();
                    count > 2
                })
            }
            Filter::Safe => !child.generate_moves(|moves| {
                moves.into_iter().any(|reply| {
                    checkers.has(reply.to)
                        || (is_capture(&child, reply)
                            && child.piece_on(reply.to).is_none()
                            && checkers.has(Square::new(reply.to.file(), reply.from.rank())))
                })
            }),
        }
    }
}

/// Isolate filter work from move generation, evaluation and recursive search.
/// Run through regression/a2/quiescence/generation.py with the frozen sample.
#[test]
#[ignore = "local timing with the A2.6A sample"]
fn check_generation_cost() {
    use std::{hint::black_box, time::Instant};
    let fens = std::fs::read_to_string(std::env::var("A26_FENS").unwrap()).unwrap();
    let cases: Vec<_> = fens
        .lines()
        .map(|fen| Position::from_fen(fen).unwrap())
        .filter(|p| p.board.checkers().is_empty())
        .map(|p| {
            let moves: Vec<_> = p
                .legal_moves()
                .into_iter()
                .filter(|&m| !is_capture(&p.board, m) && m.promotion != Some(Piece::Queen))
                .collect();
            (p.board, moves)
        })
        .collect();
    let filters = [
        ("Q2", Filter::All),
        ("discovered", Filter::Discovered),
        ("double", Filter::Double),
        ("few", Filter::Few),
        ("safe", Filter::Safe),
    ];
    for round in 0..11 {
        for j in 0..filters.len() {
            let (name, filter) = filters[(j + round) % filters.len()];
            let mut total = 0;
            let start = Instant::now();
            for _ in 0..200 {
                for (board, moves) in black_box(&cases) {
                    let c = Candidates::new(board, filter);
                    total += moves.iter().filter(|&&m| c.accepts(board, m)).count();
                }
            }
            let ns = start.elapsed().as_nanos();
            if round > 0 {
                println!("generation {name} {} {total} {ns}", cases.len());
            }
        }
    }
}
