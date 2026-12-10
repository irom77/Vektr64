use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

use vektr::bench::POSITIONS;
use vektr::position::Position;
use vektr::search::{Limits, Searcher};
use vektr::smp::Pool;

#[test]
fn one_thread_pool_matches_searcher() {
    for fen in POSITIONS {
        let pos = Position::from_fen(fen).unwrap();
        let a = Pool::new(16).search(&pos, &Limits::depth(8), &mut |_, _| {});
        let b = Searcher::new(16).search(&mut pos.clone(), &Limits::depth(8), &mut |_, _| {});
        assert_eq!(a.nodes, b.nodes, "{fen}");
        assert_eq!(a.best_move, b.best_move, "{fen}");
    }
}

#[test]
fn three_threads_find_mate_in_one() {
    let pos = Position::from_fen("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1").unwrap();
    let mut pool = Pool::new(16);
    pool.set_threads(3);
    let r = pool.search(&pos, &Limits::depth(6), &mut |_, _| {});
    assert_eq!(pos.move_to_uci(r.best_move.unwrap()), "a1a8");
}

#[test]
fn three_threads_respect_the_clock() {
    let pos = Position::from_fen(POSITIONS[0]).unwrap();
    let mut pool = Pool::new(16);
    pool.set_threads(3);
    let limits = Limits { soft_ms: Some(100), hard_ms: Some(200), ..Limits::default() };
    let mut last = 0;
    let start = Instant::now();
    let r = pool.search(&pos, &limits, &mut |r, _| last = r.nodes);
    assert!(start.elapsed() < Duration::from_millis(400), "took {:?}", start.elapsed());
    assert!(r.best_move.is_some());
    assert!(r.nodes >= last);
}

#[test]
fn pool_search_returns_with_no_helper_left() {
    let pos = Position::from_fen(POSITIONS[0]).unwrap();
    let mut pool = Pool::new(16);
    pool.set_threads(3);
    let stop = pool.stop_flag();
    let stopper = std::thread::spawn(move || {
        std::thread::sleep(Duration::from_millis(50));
        stop.store(true, Ordering::Relaxed);
    });
    let start = Instant::now();
    let r = pool.search(&pos, &Limits::infinite(), &mut |_, _| {});
    assert!(start.elapsed() < Duration::from_millis(500), "took {:?}", start.elapsed());
    assert!(r.best_move.is_some());
    stopper.join().unwrap();
    let r = pool.search(&pos, &Limits::depth(4), &mut |_, _| {});
    assert_eq!(r.depth, 4);
}

#[test]
fn settings_survive_a_rebuild() {
    let mut pool = Pool::new(16);
    assert!(pool.set_param("tm_divisor", 33));
    pool.set_threads(2);
    assert_eq!(pool.params().tm_divisor, 33);
    pool.set_hash(8);
    assert_eq!(pool.params().tm_divisor, 33);
    assert_eq!(pool.threads(), 2);
}

#[test]
fn a_user_stop_stays_set_after_search_returns() {
    let pos = Position::from_fen(POSITIONS[0]).unwrap();
    for threads in [1, 3] {
        let mut pool = Pool::new(16);
        pool.set_threads(threads);
        let stop = pool.stop_flag();
        stop.store(true, Ordering::Relaxed);
        let r = pool.search(&pos, &Limits::infinite(), &mut |_, _| {});
        assert!(r.best_move.is_some());
        assert!(stop.load(Ordering::Relaxed), "stop cleared with {threads} thread(s)");
        stop.store(false, Ordering::Relaxed);
        assert_eq!(pool.search(&pos, &Limits::depth(4), &mut |_, _| {}).depth, 4);
        assert!(!stop.load(Ordering::Relaxed), "pool set the user's flag with {threads} thread(s)");
    }
}
