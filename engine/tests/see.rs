use vektr::{position::Position, see::see};

/// `(fen, move, expected)`
const CASES: &[(&str, &str, i32)] = &[
    ("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5", 100),     // free pawn
    ("4k3/8/4p3/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5", 0),     // pawn for pawn
    ("4k3/8/4p3/3p4/8/8/3Q4/4K3 w - - 0 1", "d2d5", -800),  // queen takes defended pawn
    ("4k3/8/4p3/3p4/8/8/3R4/3RK3 w - - 0 1", "d2d5", -300), // rook, backed by a rook, pawn-defended
    ("3rk3/8/8/3p4/8/8/3R4/3RK3 w - - 0 1", "d2d5", 100),   // x-ray: second rook wins the exchange
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", 100),     // en passant
    ("3rk3/4P3/8/8/8/8/8/4K3 w - - 0 1", "e7d8q", 400),     // capture and promote, queen then lost to the king
    ("4k3/8/8/8/8/2n5/1P6/K7 w - - 0 1", "b2c3", 300),      // free knight
    ("4k3/8/8/8/8/8/3p4/3K4 w - - 0 1", "d1d2", 100),       // king takes an undefended pawn
];

#[test]
fn exchange_values() {
    for &(fen, mv, expected) in CASES {
        let p = Position::from_fen(fen).unwrap();
        let m = p.legal_moves().into_iter().find(|&m| p.move_to_uci(m) == mv).unwrap_or_else(|| panic!("{mv} illegal in {fen}"));
        assert_eq!(see(&p.board, m), expected, "{fen} {mv}");
    }
}
