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

#[test]
fn a_deep_entry_survives_a_shallow_one_in_its_pair() {
    let t = TT::new(1);
    // Keys differing only in bit 0 or above the index bits share a pair of slots.
    let (deep, other, third) = (0x10u64, 0x11u64, 0x10u64 | 1 << 40);
    t.store(deep, 0, Entry { mv: None, score: 1, depth: 12, bound: Bound::Exact });
    t.store(other, 0, Entry { mv: None, score: 2, depth: 1, bound: Bound::Lower });
    t.store(third, 0, Entry { mv: None, score: 3, depth: 2, bound: Bound::Lower });
    assert_eq!(t.probe(deep, 0).unwrap().depth, 12);
    assert_eq!(t.probe(third, 0).unwrap().depth, 2);
    assert!(t.probe(other, 0).is_none());
}

#[test]
fn a_much_shallower_bound_does_not_replace_the_same_position() {
    let t = TT::new(1);
    t.store(9, 0, Entry { mv: None, score: 5, depth: 10, bound: Bound::Lower });
    t.store(9, 0, Entry { mv: None, score: -5, depth: 3, bound: Bound::Upper });
    assert_eq!(t.probe(9, 0).unwrap().depth, 10);
    t.store(9, 0, Entry { mv: None, score: 7, depth: 3, bound: Bound::Exact });
    assert_eq!(t.probe(9, 0).unwrap().score, 7);
}

#[test]
fn old_entries_give_way_after_new_searches() {
    let t = TT::new(1);
    let (a, b, c) = (0x20u64, 0x21u64, 0x20u64 | 1 << 40);
    t.store(a, 0, Entry { mv: None, score: 1, depth: 12, bound: Bound::Exact });
    t.store(b, 0, Entry { mv: None, score: 1, depth: 11, bound: Bound::Exact });
    t.new_search();
    t.new_search();
    t.store(c, 0, Entry { mv: None, score: 1, depth: 1, bound: Bound::Exact });
    assert!(t.probe(c, 0).is_some());
    // The shallower of the two old entries made room.
    assert!(t.probe(b, 0).is_none());
    assert!(t.probe(a, 0).is_some());
}
