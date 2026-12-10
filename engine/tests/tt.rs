use vektr::{
    tt::{Bound, Entry, TT},
    MATE,
};

#[test]
fn stores_and_probes() {
    let t = TT::new(1);
    t.store(42, 0, Entry { mv: None, score: 17, depth: 5, bound: Bound::Exact });
    let e = t.probe(42, 0).unwrap();
    assert_eq!((e.score, e.depth, e.bound), (17, 5, Bound::Exact));
    assert!(t.probe(43, 0).is_none());
}

#[test]
fn mate_scores_are_rebased_on_ply() {
    let t = TT::new(1);
    // at ply 4 we found "mate 3 plies from here": score MATE - 7
    t.store(7, 4, Entry { mv: None, score: MATE - 7, depth: 9, bound: Bound::Exact });
    assert_eq!(t.probe(7, 10).unwrap().score, MATE - 13);
    t.store(8, 4, Entry { mv: None, score: -(MATE - 7), depth: 9, bound: Bound::Exact });
    assert_eq!(t.probe(8, 10).unwrap().score, -(MATE - 13));
}

#[test]
fn size_respects_the_budget() {
    let t = TT::new(16);
    assert!(t.size_bytes() <= 16 * 1024 * 1024 && t.size_bytes() > 4 * 1024 * 1024);
    assert!(TT::new(0).size_bytes() > 0);
}

#[test]
fn shared_table_survives_concurrent_writers() {
    let t = std::sync::Arc::new(TT::new(1));
    let workers: Vec<_> = (0..4u64).map(|w| {
        let t = t.clone();
        std::thread::spawn(move || {
            for i in 0..200_000u64 {
                let key = (i * 4 + w).wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
                let score = (key % 2000) as i32 - 1000;
                t.store(key, 0, Entry { mv: None, score, depth: (key % 50) as u8, bound: Bound::Lower });
                if let Some(e) = t.probe(key, 0) {
                    // A hit always carries the data stored with that same key.
                    assert_eq!((e.score, e.depth), (score, (key % 50) as u8));
                }
            }
        })
    }).collect();
    for w in workers { w.join().unwrap(); }
}

#[test]
fn clear_empties_a_shared_table() {
    let t = TT::new(1);
    t.store(42, 0, Entry { mv: None, score: 1, depth: 1, bound: Bound::Exact });
    t.clear();
    assert!(t.probe(42, 0).is_none());
}
