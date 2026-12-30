#![cfg(feature = "search-trace")]
use vektr::{position::Position, search::Searcher, INF};

const FORK: &str = "1b1rr1k1/1p3ppp/p7/3q1N2/5n2/1P1B1P1P/PB1Q4/3R1R1K w - - 1 23";

fn probe(fen: &str, mv: &str, mode: &str) -> (u64, Vec<String>) {
    let mut pos = Position::from_fen(fen).unwrap();
    let mut s = Searcher::new(1);
    s.screen_captures(mode, false).unwrap();
    s.play_boundary_move(&mut pos, mv).unwrap();
    let original = pos.board.clone();
    let (_, _, pv) = s.boundary(&mut pos, -INF, INF);
    assert_eq!(pos.board, original);
    assert_eq!(pos.history_len(), 1);
    let (entries, hits) = s.boundary_counts();
    assert_eq!(entries, 1);
    (hits, pv)
}

#[test]
fn both_g7_captures_remove_cover_but_only_the_knight_uncovers_the_bishop() {
    for mv in ["f5g7", "b2g7"] {
        for mode in ["cover", "captures", "full"] {
            let (hits, line) = probe(FORK, mv, mode);
            assert_eq!(hits, 1);
            assert!(!line.is_empty());
        }
        assert_eq!(probe(FORK, mv, "exchange").0, 0);
    }
    assert_eq!(probe(FORK, "f5g7", "uncover").0, 1);
    assert_eq!(probe(FORK, "b2g7", "uncover").0, 0);
}

#[test]
fn quiet_and_en_passant_moves_are_classified_by_the_victim() {
    let ep = "8/8/8/3pP3/2k5/8/8/K7 w - d6 0 2";
    assert_eq!(probe(ep, "e5d6", "cover").0, 1);
    assert_eq!(probe(ep, "e5d6", "exchange").0, 0);
    for mode in ["cover", "exchange", "captures", "uncover"] {
        assert_eq!(probe(FORK, "b2d4", mode).0, 0);
    }
}

#[test]
fn full_ply_handles_stalemate_and_disables_stand_pat() {
    let mut s = Searcher::new(1);
    s.screen_captures("full", false).unwrap();
    let mut pos = Position::from_fen("7k/5K2/6Q1/8/8/8/8/8 b - - 0 1").unwrap();
    assert_eq!(s.boundary(&mut pos, -INF, INF).1, 0);
    let mut regular = Position::startpos();
    let (_, _, line) = s.boundary(&mut regular, -INF, -20000);
    assert_eq!(line.len(), 1);
    assert_eq!(s.boundary_counts(), (2, 2));
}
