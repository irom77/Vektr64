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
    let spec = vektr::params::spec();
    assert!(!spec.is_empty());
    for (name, default, ..) in spec {
        assert_eq!(p.get(name), Some(default), "{name}");
    }
}

#[test]
fn spec_lists_every_parameter_once_with_its_range() {
    let s = vektr::params::spec();
    assert_eq!(s[0].0, "tm_divisor");
    let mut names: Vec<_> = s.iter().map(|x| x.0).collect();
    names.sort();
    names.dedup();
    assert_eq!(names.len(), s.len());
    assert!(s.iter().all(|&(_, d, lo, hi)| lo <= d && d <= hi));
}

#[test]
fn set_clamps_and_rejects_unknown_names() {
    let mut p = Params::default();
    let &(_, _, lo, hi) = vektr::params::spec().iter().find(|s| s.0 == "tm_divisor").unwrap();
    assert!(p.set("tm_divisor", hi + 999));
    assert_eq!(p.tm_divisor, hi);
    assert!(p.set("TM_Divisor", lo - 5));
    assert_eq!(p.get("tm_divisor"), Some(lo));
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
