#![cfg(feature = "search-trace")]

use vektr::{position::Position, search::Searcher, INF};

fn added(fen: &str, filter: &str) -> u64 {
    let mut pos = Position::from_fen(fen).unwrap();
    let board = pos.board.clone();
    let mut s = Searcher::new(1);
    s.screen_checks(filter, false).unwrap();
    s.boundary(&mut pos, -INF, INF);
    assert_eq!(pos.board, board);
    assert_eq!(pos.history_len(), 0);
    let (entries, checks) = s.boundary_counts();
    assert_eq!(entries, 1);
    checks
}

#[test]
fn discovered_and_double_are_distinct() {
    let fen = "4k3/8/8/8/8/8/4B3/K3R3 w - - 0 1";
    assert_eq!(added(fen, "discovered"), 9);
    assert_eq!(added(fen, "double"), 2);
    assert_eq!(added(fen, "few"), 0);
    assert_eq!(added(fen, "safe"), 9);
}

#[test]
fn special_checks_and_en_passant_evasion() {
    assert_eq!(added("5k2/8/8/8/8/8/8/4K2R w K - 0 1", "Q2"), 3);
    assert_eq!(added("8/3P1k2/8/8/8/8/8/K7 w - - 0 1", "Q2"), 1);
    let ep = "8/8/8/3k4/3p4/8/4P3/K7 w - - 0 1";
    assert_eq!(added(ep, "Q2"), 1);
    assert_eq!(added(ep, "safe"), 0);
}

#[test]
fn mandatory_evasions_are_identical_and_quiet_checks_stop_at_entry() {
    // Black is in check. Its replies are mandatory, even in the narrowest filter.
    let fen = "4k3/8/8/8/8/8/8/K3R3 b - - 0 1";
    for filter in ["Q2", "discovered", "double", "few", "safe"] {
        assert_eq!(added(fen, filter), 0);
    }
}
