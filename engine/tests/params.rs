use vektr::params::Params;
use vektr::position::Position;
use vektr::search::{Limits, Searcher};

fn nodes(s: &mut Searcher) -> Vec<u64> {
    vektr::bench::POSITIONS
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
