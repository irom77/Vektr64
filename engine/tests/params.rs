use vektr::params::Params;
use vektr::position::Position;
use vektr::search::{Limits, Searcher};

const BENCH_FENS: [&str; 4] = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r2q1rk1/pp2ppbp/2np1np1/2pP4/2P1P1b1/2N2N2/PP2BPPP/R1BQ1RK1 w - - 0 9",
];

fn nodes(s: &mut Searcher) -> Vec<u64> {
    BENCH_FENS
        .iter()
        .map(|fen| {
            s.new_game();
            let mut p = Position::from_fen(fen).unwrap();
            s.search(&mut p, &Limits::depth(5), &mut |_, _| {}).nodes
        })
        .collect()
}

#[test]
fn defaults_come_from_the_file() {
    let p = Params::default();
    assert_eq!((p.tm_divisor, p.tm_soft_pct, p.tm_hard_pct, p.history_max), (30, 50, 200, 70000));
}

#[test]
fn spec_lists_every_parameter_once_with_its_range() {
    let s = vektr::params::spec();
    assert_eq!(s[0], ("tm_divisor", 30, 10, 60));
    let mut names: Vec<_> = s.iter().map(|x| x.0).collect();
    names.sort();
    names.dedup();
    assert_eq!(names.len(), s.len());
    assert!(s.iter().all(|&(_, d, lo, hi)| lo <= d && d <= hi));
}

#[test]
fn set_clamps_and_rejects_unknown_names() {
    let mut p = Params::default();
    assert!(p.set("tm_divisor", 999));
    assert_eq!(p.tm_divisor, 60);
    assert!(p.set("TM_Divisor", -5));
    assert_eq!(p.get("tm_divisor"), Some(10));
    assert!(!p.set("no_such_thing", 1));
    assert_eq!(p.get("no_such_thing"), None);
}

#[test]
fn every_parameter_at_its_default_leaves_the_search_unchanged() {
    let baseline = nodes(&mut Searcher::new(16));
    for (name, default, ..) in vektr::params::spec() {
        let mut s = Searcher::new(16);
        assert!(s.set_param(name, default), "{name}");
        assert_eq!(s.params().get(name), Some(default));
        assert_eq!(nodes(&mut s), baseline, "{name}");
    }
}
