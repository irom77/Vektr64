//! Static exchange evaluation: what a capture wins or loses once both sides have
//! recaptured on the square as long as it pays.

use cozy_chess::{
    get_bishop_moves, get_king_moves, get_knight_moves, get_pawn_attacks, get_rook_moves, BitBoard, Board, Move, Piece,
    Square,
};

/// Piece values for the exchange. The king is worth more than everything else together.
const VALUE: [i32; 6] = [100, 300, 300, 500, 900, 10000];

/// The pieces of `side` that attack `target` when only `occ` is on the board.
fn attackers(board: &Board, target: Square, side: cozy_chess::Color, occ: BitBoard) -> BitBoard {
    let diag = board.pieces(Piece::Bishop) | board.pieces(Piece::Queen);
    let line = board.pieces(Piece::Rook) | board.pieces(Piece::Queen);
    let all = (get_pawn_attacks(target, !side) & board.pieces(Piece::Pawn))
        | (get_knight_moves(target) & board.pieces(Piece::Knight))
        | (get_bishop_moves(target, occ) & diag)
        | (get_rook_moves(target, occ) & line)
        | (get_king_moves(target) & board.pieces(Piece::King));
    all & board.colors(side) & occ
}

/// Material won (positive) or lost by the capture `mv`, followed by the best run of
/// recaptures on its destination square, each side free to stop. Pins are ignored
/// after the first move. A pawn that recaptures on the last rank is counted as a pawn.
pub fn see(board: &Board, mv: Move) -> i32 {
    let target = mv.to;
    let mover = board.piece_on(mv.from).unwrap_or(Piece::Pawn);
    let mut occ = board.occupied() ^ mv.from.bitboard();

    let mut victim = board.piece_on(target).map_or(0, |p| VALUE[p as usize]);
    if mover == Piece::Pawn && mv.from.file() != target.file() && board.piece_on(target).is_none() {
        // En passant: the captured pawn stands beside the mover, not on the target.
        victim = VALUE[Piece::Pawn as usize];
        occ ^= Square::new(target.file(), mv.from.rank()).bitboard();
    }
    let mut on_square = VALUE[mover as usize];
    let mut gain = [0i32; 32];
    gain[0] = victim;
    if let Some(promoted) = mv.promotion {
        on_square = VALUE[promoted as usize];
        gain[0] += on_square - VALUE[Piece::Pawn as usize];
    }

    let mut side = !board.side_to_move();
    let mut n = 1;
    while n < gain.len() - 1 {
        let mine = attackers(board, target, side, occ);
        let Some((piece, from)) = [Piece::Pawn, Piece::Knight, Piece::Bishop, Piece::Rook, Piece::Queen, Piece::King]
            .into_iter()
            .find_map(|p| (mine & board.pieces(p)).next_square().map(|sq| (p, sq)))
        else {
            break;
        };
        // The king may capture only when nothing of the other side still attacks the square.
        if piece == Piece::King && !attackers(board, target, !side, occ ^ from.bitboard()).is_empty() {
            break;
        }
        gain[n] = on_square - gain[n - 1];
        on_square = VALUE[piece as usize];
        occ ^= from.bitboard();
        side = !side;
        n += 1;
    }
    for i in (1..n).rev() {
        gain[i - 1] = -(-gain[i - 1]).max(gain[i]);
    }
    gain[0]
}
