//! A2.6A.5 offline predicates on the move entering quiescence.
use super::*;
use cozy_chess::{get_bishop_moves, get_king_moves, get_rook_moves, BitBoard};

#[derive(Clone, Copy)]
pub(super) enum Trigger {
    Full,
    Captures,
    Cover,
    Exchange,
    Uncover,
}

impl Trigger {
    fn matches(self, before: &Board, mv: Move, after: &Board) -> bool {
        if !is_capture(before, mv) {
            return false;
        }
        let victim = before.piece_on(mv.to).unwrap_or(Piece::Pawn);
        let king = after.king(after.side_to_move());
        match self {
            Self::Full | Self::Captures => true,
            Self::Exchange => victim != Piece::Pawn,
            Self::Cover => {
                let taken = if before.piece_on(mv.to).is_none() {
                    Square::new(mv.to.file(), mv.from.rank())
                } else {
                    mv.to
                };
                victim == Piece::Pawn && get_king_moves(king).has(taken)
            }
            Self::Uncover => {
                let targets = king.bitboard()
                    | get_king_moves(king)
                    | (after.colors(after.side_to_move())
                        & (after.pieces(Piece::Queen) | after.pieces(Piece::Rook)));
                let stationary = before.colors(before.side_to_move()) & !mv.from.bitboard();
                for (piece, rays) in [
                    (
                        Piece::Bishop,
                        get_bishop_moves as fn(Square, BitBoard) -> BitBoard,
                    ),
                    (Piece::Rook, get_rook_moves),
                ] {
                    let sliders = stationary & (before.pieces(piece) | before.pieces(Piece::Queen));
                    for sq in sliders {
                        let new = rays(sq, after.occupied()) & !rays(sq, before.occupied());
                        if !(new & targets).is_empty() {
                            return true;
                        }
                    }
                }
                false
            }
        }
    }
}

impl Searcher {
    pub fn screen_captures(&mut self, mode: &str, audit: bool) -> Result<(), String> {
        let trigger = match mode {
            "full" => Trigger::Full,
            "captures" => Trigger::Captures,
            "cover" => Trigger::Cover,
            "exchange" => Trigger::Exchange,
            "uncover" => Trigger::Uncover,
            _ => return Err("unknown capture trigger".into()),
        };
        self.screen_q(false, audit);
        self.trace.as_mut().unwrap().capture = Some(trigger);
        Ok(())
    }

    /// Seed ply zero from the real predecessor for standalone probes.
    pub fn play_boundary_move(&mut self, pos: &mut Position, uci: &str) -> Result<(), String> {
        let before = pos.board.clone();
        let mv = cozy_chess::util::parse_uci_move(&before, uci).map_err(|e| e.to_string())?;
        pos.play_uci(uci)?;
        self.capture_context(0, &before, mv, &pos.board);
        Ok(())
    }

    pub(super) fn capture_context(&mut self, ply: usize, before: &Board, mv: Move, after: &Board) {
        if let Some(t) = &mut self.trace {
            if let Some(trigger) = t.capture {
                t.extend[ply] = trigger.matches(before, mv, after);
            }
        }
    }

    pub(super) fn extend_entry(&mut self, ply: usize) -> bool {
        let Some(t) = &mut self.trace else {
            return false;
        };
        if t.boundary.nesting == 1
            && (matches!(t.capture, Some(Trigger::Full)) || (t.capture.is_some() && t.extend[ply]))
        {
            t.boundary.hits += 1;
            return true;
        }
        false
    }
}
