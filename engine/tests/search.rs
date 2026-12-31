use vektr::{
    bench::POSITIONS as BENCH,
    position::Position,
    search::{Limits, Searcher},
    MATE,
};

fn best(fen: &str, depth: u32) -> (String, i32) {
    let mut p = Position::from_fen(fen).unwrap();
    let r = searcher_with(&[]).search(&mut p, &Limits::depth(depth), &mut |_, _| {});
    (p.move_to_uci(r.best_move.unwrap()), r.score)
}

#[test]
fn mate_in_one() {
    let (m, s) = best("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", 3);
    assert_eq!(m, "a1a8");
    assert_eq!(s, MATE - 1);
}

#[test]
fn mate_in_two() {
    let (m, s) = best("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - - 0 1", 5);
    assert_eq!(m, "d2h6");
    assert_eq!(s, MATE - 3);
}

#[test]
fn sees_it_is_being_mated() {
    // only move Kb1, then ...Rg1#
    let (m, s) = best("6k1/8/8/8/8/6r1/7r/K7 w - - 0 1", 3);
    assert_eq!(m, "a1b1");
    assert_eq!(s, -(MATE - 2));
}

#[test]
fn wins_a_hanging_queen() {
    assert_eq!(best("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", 3).0, "d1d5");
}

#[test]
fn quiescence_does_not_grab_a_defended_pawn() {
    // Qxd5 loses the queen to the e6 pawn; depth 1 must see it through quiescence
    assert_ne!(best("4k3/8/4p3/3p4/8/8/8/3QK3 w - - 0 1", 1).0, "d1d5");
}

#[test]
fn stalemate_scores_zero_and_has_no_move() {
    let mut p = Position::from_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1").unwrap();
    let r = searcher_with(&[]).search(&mut p, &Limits::depth(3), &mut |_, _| {});
    assert!(r.best_move.is_none());
    assert_eq!(r.score, 0);
}

#[test]
fn winning_side_avoids_threefold() {
    // White is a queen up. The position after Qe2 (black to move, Kg8) has already
    // occurred twice in the game, so Qd2-e2 now would be a threefold.
    let mut p = Position::from_fen("6k1/8/8/8/8/8/5Q2/6K1 w - - 0 1").unwrap();
    for m in ["f2e2", "g8h8", "e2f2", "h8g8", "f2e2", "g8h8", "e2d2", "h8g8"] {
        p.play_uci(m).unwrap();
    }
    assert!(!p.is_draw(0));
    let r = searcher_with(&[]).search(&mut p, &Limits::depth(4), &mut |_, _| {});
    assert_ne!(p.move_to_uci(r.best_move.unwrap()), "d2e2");
    assert!(r.score > 500);
}

#[test]
fn hard_limit_of_one_ms_still_returns_a_legal_move() {
    let mut p = Position::startpos();
    let l = Limits { depth: None, nodes: None, soft_ms: Some(0), hard_ms: Some(1), ponder: None };
    let r = searcher_with(&[]).search(&mut p, &l, &mut |_, _| {});
    assert!(p.legal_moves().contains(&r.best_move.unwrap()));
    assert!(r.depth >= 1);
}

#[test]
fn node_limit_is_respected() {
    let mut p = Position::startpos();
    let l = Limits { depth: None, nodes: Some(20_000), soft_ms: None, hard_ms: None, ponder: None };
    let r = searcher_with(&[]).search(&mut p, &l, &mut |_, _| {});
    assert!(r.nodes < 20_000 + 4096);
}

#[test]
fn stop_flag_ends_an_infinite_search() {
    let mut s = searcher_with(&[]);
    let flag = s.stop_flag();
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_millis(50));
        flag.store(true, std::sync::atomic::Ordering::Relaxed);
    });
    let t = std::time::Instant::now();
    let r = s.search(&mut Position::startpos(), &Limits::infinite(), &mut |_, _| {});
    assert!(t.elapsed().as_millis() < 1000);
    assert!(r.best_move.is_some());
}

#[test]
fn pv_is_a_legal_line_starting_with_best_move() {
    let mut p = Position::startpos();
    let r = searcher_with(&[]).search(&mut p, &Limits::depth(5), &mut |_, _| {});
    assert_eq!(r.pv[0], r.best_move.unwrap());
    for m in &r.pv {
        assert!(p.legal_moves().contains(m));
        p.play(*m);
    }
}

#[test]
fn finds_the_fine_70_key_move() {
    // Lasker–Reichhelm: only Kb1 wins; needs a working transposition table to reach depth.
    // Every table size from 1 to 64 MiB settles on Kb1 by depth 30; shallower depths
    // flip between Kb1 and Kb2 depending on which entries were overwritten.
    let mut p = Position::from_fen("8/k7/3p4/p2P1p2/P2P1P2/8/8/K7 w - - 0 1").unwrap();
    let r = searcher_sized(64, &[]).search(&mut p, &Limits::depth(30), &mut |_, _| {});
    assert_eq!(p.move_to_uci(r.best_move.unwrap()), "a1b1");
    assert!(r.score > 250, "score = {}", r.score);
    // 20M with the hand-written evaluation; 98.2M measured with the bootstrap network.
    assert!(r.nodes < 150_000_000, "nodes = {}", r.nodes);
}

#[test]
fn reaches_depth_7_from_startpos_in_under_one_million_nodes() {
    let mut p = Position::startpos();
    let r = searcher_with(&[]).search(&mut p, &Limits::depth(7), &mut |_, _| {});
    assert!(r.nodes < 1_000_000, "nodes = {}", r.nodes);
}

#[test]
fn mate_distance_is_exact_with_a_warm_table() {
    let mut p = Position::from_fen("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1").unwrap();
    let mut s = searcher_with(&[]);
    s.search(&mut p, &Limits::depth(6), &mut |_, _| {});
    let r = s.search(&mut p, &Limits::depth(6), &mut |_, _| {});
    assert_eq!(r.score, MATE - 1);
}

/// Plays `fen` with one long-lived searcher as White. Black replies with the move
/// leading to the most-repeated position, or a pseudo-random move when none repeats.
/// Returns the ply at which a position occurred for the third time, if any.
fn first_threefold(fen: &str, plies: usize, nodes: u64, seed: u64) -> Option<usize> {
    use std::collections::HashMap;
    let mut p = Position::from_fen(fen).unwrap();
    let mut s = searcher_sized(64, &[]);
    let mut rng = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
    let mut seen: HashMap<u64, u32> = HashMap::new();
    seen.insert(p.board.hash(), 1);
    for ply in 0..plies {
        let moves = p.legal_moves();
        if moves.is_empty() {
            return None;
        }
        let mv = if ply % 2 == 0 {
            let l = Limits { depth: None, nodes: Some(nodes), soft_ms: None, hard_ms: None, ponder: None };
            s.search(&mut p, &l, &mut |_, _| {}).best_move.unwrap()
        } else {
            let count = |m: &cozy_chess::Move| {
                let mut b = p.board.clone();
                b.play_unchecked(*m);
                seen.get(&b.hash()).copied().unwrap_or(0)
            };
            let best = moves.iter().copied().max_by_key(|m| count(m)).unwrap();
            if count(&best) > 0 {
                best
            } else {
                rng ^= rng << 13;
                rng ^= rng >> 7;
                rng ^= rng << 17;
                moves[(rng % moves.len() as u64) as usize]
            }
        };
        p.play(mv);
        let n = seen.entry(p.board.hash()).or_insert(0);
        *n += 1;
        if *n >= 3 {
            return Some(ply);
        }
    }
    None
}

#[test]
fn warm_table_does_not_walk_into_threefold_when_winning() {
    // White is a rook up in a blocked position and Black can only shuffle. With
    // entries left in the table from earlier moves, White used to repeat.
    let fen = "4k3/8/1p1p1p1p/pPpPpPpP/P1P1P1P1/8/8/R3K3 w - - 0 1";
    for seed in 1..=4 {
        assert_eq!(first_threefold(fen, 60, 300_000, seed), None, "seed {seed}");
    }
}

#[test]
fn a_position_scores_the_same_however_it_was_reached() {
    let mut played = Position::startpos();
    for m in ["e2e4", "e7e5", "g1f3", "b8c6"] {
        played.play_uci(m).unwrap();
    }
    let mut parsed =
        Position::from_fen("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3").unwrap();
    let a = searcher_with(&[]).search(&mut played, &Limits::depth(5), &mut |_, _| {});
    let b = searcher_with(&[]).search(&mut parsed, &Limits::depth(5), &mut |_, _| {});
    assert_eq!((a.score, a.nodes), (b.score, b.nodes));
}

/// The embedded network with every feature weight halved: a different network whose
/// accumulators differ from the embedded one's.
fn halved_net() -> std::sync::Arc<vektr::nnue::Network> {
    let mut bytes = vektr::nnue::DEFAULT_NET.to_vec();
    for w in bytes[12..12 + vektr::nnue::INPUTS * vektr::nnue::HIDDEN * 2].chunks_exact_mut(2) {
        let v = i16::from_le_bytes([w[0], w[1]]) / 2;
        w.copy_from_slice(&v.to_le_bytes());
    }
    std::sync::Arc::new(vektr::nnue::Network::from_bytes(&bytes).unwrap())
}

const TACTICAL: [&str; 4] = [
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
    "1n2k3/P7/8/8/8/8/7p/4K1N1 w - - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
];

fn run(s: &mut Searcher, fen: &str, depth: u32) -> (i32, u64) {
    let mut p = Position::from_fen(fen).unwrap();
    let r = s.search(&mut p, &Limits::depth(depth), &mut |_, _| {});
    (r.score, r.nodes)
}

#[test]
fn a_reused_searcher_matches_a_fresh_one() {
    let mut reused = searcher_with(&[]);
    for (i, fen) in TACTICAL.iter().enumerate() {
        reused.new_game();
        let fresh = run(&mut searcher_with(&[]), fen, 4);
        assert_eq!(run(&mut reused, fen, 4), fresh, "position {i}");
    }
}

#[test]
fn a_new_network_is_used_from_the_next_search() {
    let net = halved_net();
    let mut reused = searcher_with(&[]);
    for (i, fen) in TACTICAL.iter().enumerate() {
        run(&mut reused, fen, 3);
        reused.set_network(net.clone());
        reused.new_game();
        let mut fresh = searcher_with(&[]);
        fresh.set_network(net.clone());
        assert_eq!(run(&mut reused, fen, 4), run(&mut fresh, fen, 4), "position {i}");
        reused.set_network(vektr::nnue::Network::embedded());
    }
}

/// With debug assertions on (plain `cargo test`) every static evaluation in the search is
/// checked against a from-scratch evaluation of the board.
#[test]
fn incremental_accumulators_match_refresh_at_every_node() {
    for fen in TACTICAL {
        run(&mut searcher_with(&[]), fen, 4);
    }
}

/// With no captures anywhere, a depth-1 search is the best of `-evaluate_board(child)`,
/// computed here from scratch, so a stale or missing root accumulator shows even in release.
#[test]
fn depth_one_equals_the_best_child_evaluated_from_scratch() {
    let net = vektr::nnue::Network::embedded();
    for fen in ["4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", "4k3/8/8/8/8/8/8/R3K3 b - - 0 1", "4k3/p7/8/8/8/8/8/1N2K3 w - - 0 1"] {
        let mut p = Position::from_fen(fen).unwrap();
        let expected = p
            .legal_moves()
            .iter()
            .map(|&m| {
                let mut c = p.clone();
                c.play(m);
                -net.evaluate_board(&c.board)
            })
            .max()
            .unwrap();
        let mut s = searcher_with(&[]);
        // Searched twice so the second run also starts from a root left over by the first.
        for _ in 0..2 {
            let r = s.search(&mut p, &Limits::depth(1), &mut |_, _| {});
            assert_eq!(r.score, expected, "{fen}");
            s.new_game();
        }
    }
}

/// What this plan shipped for every parameter but the switches (which start at 0).
/// Tests build on these so that they do not change when the params file does.
const SHIPPED: [(&str, i32); 27] = [
    ("tm_divisor", 30),
    ("tm_soft_pct", 50),
    ("tm_hard_pct", 200),
    ("history_max", 70000),
    ("null_min_depth", 3),
    ("null_base", 3),
    ("null_depth_div", 4),
    ("lmr_min_depth", 3),
    ("lmr_min_moves", 3),
    ("lmr_base", 75),
    ("lmr_div", 225),
    ("asp_min_depth", 4),
    ("asp_window", 25),
    ("rfp_max_depth", 7),
    ("rfp_margin", 80),
    ("lmp_max_depth", 8),
    ("lmp_base", 3),
    ("fut_max_depth", 6),
    ("fut_base", 100),
    ("fut_margin", 100),
    ("iir_min_depth", 4),
    ("razor_max_depth", 3),
    ("razor_margin", 250),
    ("se_min_depth", 8),
    ("se_margin", 2),
    ("pc_min_depth", 5),
    ("pc_margin", 200),
];

const SWITCHES: [&str; 14] = [
    "pvs", "null_move", "lmr", "see", "aspiration", "rfp", "lmp", "futility", "cont_hist", "iir",
    "razoring", "singular", "probcut", "history_malus",
];

/// The five older switches, on.
const ON5: [(&str, i32); 5] =
    [("pvs", 1), ("null_move", 1), ("lmr", 1), ("see", 1), ("aspiration", 1)];

/// A searcher with `ON5` and then `extra` applied.
fn searcher_on5(hash_mb: usize, extra: &[(&str, i32)]) -> Searcher {
    let settings: Vec<(&str, i32)> = ON5.iter().chain(extra).copied().collect();
    searcher_sized(hash_mb, &settings)
}

/// A searcher with a table of `hash_mb` MiB, every switch in `SWITCHES` off and every other
/// parameter at the value this plan shipped, then `settings` applied.
fn searcher_sized(hash_mb: usize, settings: &[(&str, i32)]) -> Searcher {
    let mut s = Searcher::new(hash_mb);
    for name in SWITCHES {
        assert!(s.set_param(name, 0), "unknown parameter {name}");
    }
    for (name, value) in SHIPPED.iter().chain(settings) {
        assert!(s.set_param(name, *value), "unknown parameter {name}");
    }
    s
}

/// A searcher with a 16 MiB table and the given parameters set.
fn searcher_with(settings: &[(&str, i32)]) -> Searcher {
    searcher_sized(16, settings)
}

/// Nodes searched from `fen` to `depth`.
fn nodes_at(s: &mut Searcher, fen: &str, depth: u32) -> u64 {
    let mut p = Position::from_fen(fen).unwrap();
    s.search(&mut p, &Limits::depth(depth), &mut |_, _| {}).nodes
}

/// `(fen, depth, best move, table MiB)`: the positions of the tactical tests above.
const TACTICS: &[(&str, u32, &str, usize)] = &[
    ("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", 3, "a1a8", 16),
    ("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - - 0 1", 5, "d2h6", 16),
    ("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", 3, "d1d5", 16),
    ("8/k7/3p4/p2P1p2/P2P1P2/8/8/K7 w - - 0 1", 30, "a1b1", 64),
];

/// Every `TACTICS` position still picks its move with `ON5` + `extra`, `plies_deeper` deeper.
fn solves_tactics(extra: &[(&str, i32)], plies_deeper: u32) {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_on5(mb, extra);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth + plies_deeper), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

/// With `ON5` + `extra` the mate distances are exact: mate in two, being mated with one
/// reply, and mate in one from a warm table.
fn mates_exactly(extra: &[(&str, i32)], plies_deeper: u32) {
    let d = plies_deeper;
    let mut p = Position::from_fen("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - - 0 1").unwrap();
    let r = searcher_on5(16, extra).search(&mut p, &Limits::depth(5 + d), &mut |_, _| {});
    assert_eq!(p.move_to_uci(r.best_move.unwrap()), "d2h6");
    assert_eq!(r.score, MATE - 3);

    let mut p = Position::from_fen("6k1/8/8/8/8/6r1/7r/K7 w - - 0 1").unwrap();
    let r = searcher_on5(16, extra).search(&mut p, &Limits::depth(3 + d), &mut |_, _| {});
    assert_eq!(p.move_to_uci(r.best_move.unwrap()), "a1b1");
    assert_eq!(r.score, -(MATE - 2));

    let mut p = Position::from_fen("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1").unwrap();
    let mut s = searcher_on5(16, extra);
    s.search(&mut p, &Limits::depth(6 + d), &mut |_, _| {});
    let r = s.search(&mut p, &Limits::depth(6 + d), &mut |_, _| {});
    assert_eq!(r.score, MATE - 1);
}

/// With debug assertions on, every static evaluation is checked against a refresh.
fn accumulators_match(extra: &[(&str, i32)]) {
    for fen in TACTICAL.iter().chain(BENCH.iter()) {
        run(&mut searcher_on5(16, extra), fen, 6);
    }
}

/// `extra` cuts the nodes of two bench positions at depth 8 below those of `ON5` alone.
fn fewer_nodes(extra: &[(&str, i32)]) {
    for fen in [BENCH[1], BENCH[3]] {
        let off = nodes_at(&mut searcher_on5(16, &[]), fen, 8);
        let on = nodes_at(&mut searcher_on5(16, extra), fen, 8);
        assert!(on < off, "{fen}: {on} >= {off}");
    }
}

#[test]
fn rfp_solves_the_tactics() {
    solves_tactics(&[("rfp", 1)], 0);
}

#[test]
fn rfp_mates_exactly() {
    mates_exactly(&[("rfp", 1)], 0);
}

#[test]
fn rfp_accumulators_match_refresh() {
    accumulators_match(&[("rfp", 1)]);
}

#[test]
fn rfp_searches_fewer_nodes() {
    fewer_nodes(&[("rfp", 1)]);
}

#[test]
fn lmp_solves_the_tactics() {
    solves_tactics(&[("lmp", 1)], 0);
}

#[test]
fn lmp_mates_exactly() {
    mates_exactly(&[("lmp", 1)], 0);
}

#[test]
fn lmp_accumulators_match_refresh() {
    accumulators_match(&[("lmp", 1)]);
}

#[test]
fn lmp_searches_fewer_nodes() {
    fewer_nodes(&[("lmp", 1)]);
}

#[test]
fn futility_solves_the_tactics() {
    solves_tactics(&[("futility", 1)], 0);
}

#[test]
fn futility_mates_exactly() {
    mates_exactly(&[("futility", 1)], 0);
}

#[test]
fn futility_accumulators_match_refresh() {
    accumulators_match(&[("futility", 1)]);
}

#[test]
fn futility_searches_fewer_nodes() {
    fewer_nodes(&[("futility", 1)]);
}

#[test]
fn pvs_solves_the_tactics() {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_sized(mb, &[("pvs", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn pvs_gives_the_same_score_as_plain_alpha_beta() {
    for fen in BENCH {
        let score = |pvs| {
            let mut p = Position::from_fen(fen).unwrap();
            searcher_with(&[("pvs", pvs)]).search(&mut p, &Limits::depth(6), &mut |_, _| {}).score
        };
        assert_eq!(score(1), score(0), "{fen}");
    }
}

#[test]
fn pvs_changes_the_node_count() {
    let off = nodes_at(&mut searcher_with(&[("pvs", 0)]), BENCH[1], 7);
    let on = nodes_at(&mut searcher_with(&[("pvs", 1)]), BENCH[1], 7);
    assert_ne!(on, off);
}

#[test]
fn pvs_pv_is_legal_and_starts_with_the_best_move() {
    let mut p = Position::startpos();
    let r = searcher_with(&[("pvs", 1)]).search(&mut p, &Limits::depth(5), &mut |_, _| {});
    assert_eq!(r.pv[0], r.best_move.unwrap());
    for m in &r.pv {
        assert!(p.legal_moves().contains(m));
        p.play(*m);
    }
}

#[test]
fn pvs_cut_off_mid_search_returns_the_last_completed_iteration() {
    for limit in [5_000u64, 10_000, 20_000, 40_000] {
        let mut p = Position::from_fen(BENCH[1]).unwrap();
        let l = Limits { depth: None, nodes: Some(limit), soft_ms: None, hard_ms: None, ponder: None };
        let mut last = None;
        let r = searcher_with(&[("pvs", 1)]).search(&mut p, &l, &mut |r, _| last = r.best_move);
        assert!(r.nodes >= limit, "not cut off at {limit}: {}", r.nodes);
        assert!(last.is_some());
        assert_eq!(r.best_move, last);
        assert!(p.legal_moves().contains(&r.best_move.unwrap()));
    }
}

#[test]
fn null_move_solves_the_tactics() {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_sized(mb, &[("null_move", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn null_move_searches_fewer_nodes() {
    for fen in [BENCH[1], BENCH[3]] {
        let off = nodes_at(&mut searcher_with(&[("null_move", 0)]), fen, 7);
        let on = nodes_at(&mut searcher_with(&[("null_move", 1)]), fen, 7);
        assert!(on < off, "{fen}: {on} >= {off}");
    }
}

#[test]
fn null_move_is_not_tried_with_only_king_and_pawns() {
    let fen = "8/k7/3p4/p2P1p2/P2P1P2/8/8/K7 w - - 0 1";
    let off = nodes_at(&mut searcher_with(&[("null_move", 0)]), fen, 12);
    let on = nodes_at(&mut searcher_with(&[("null_move", 1)]), fen, 12);
    assert_eq!(on, off);
}

#[test]
fn null_move_still_sees_it_is_being_mated() {
    let mut p = Position::from_fen("6k1/8/8/8/8/6r1/7r/K7 w - - 0 1").unwrap();
    let r = searcher_with(&[("null_move", 1)]).search(&mut p, &Limits::depth(3), &mut |_, _| {});
    assert_eq!(p.move_to_uci(r.best_move.unwrap()), "a1b1");
    assert_eq!(r.score, -(MATE - 2));
}

#[test]
fn null_move_mate_distance_is_exact() {
    let mut p = Position::from_fen("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - - 0 1").unwrap();
    let r = searcher_with(&[("null_move", 1)]).search(&mut p, &Limits::depth(5), &mut |_, _| {});
    assert_eq!(p.move_to_uci(r.best_move.unwrap()), "d2h6");
    assert_eq!(r.score, MATE - 3);
}

#[test]
fn null_move_accumulators_match_refresh() {
    for fen in TACTICAL.iter().chain(BENCH.iter()) {
        run(&mut searcher_with(&[("null_move", 1)]), fen, 5);
    }
}

#[test]
fn null_move_cut_off_mid_search_returns_the_last_completed_iteration() {
    for limit in [5_000u64, 10_000, 20_000, 40_000] {
        let mut p = Position::from_fen(BENCH[1]).unwrap();
        let l = Limits { depth: None, nodes: Some(limit), soft_ms: None, hard_ms: None, ponder: None };
        let mut last = None;
        let r = searcher_with(&[("null_move", 1)]).search(&mut p, &l, &mut |r, _| last = r.best_move);
        assert!(r.nodes >= limit, "not cut off at {limit}: {}", r.nodes);
        assert!(last.is_some());
        assert_eq!(r.best_move, last);
        assert!(p.legal_moves().contains(&r.best_move.unwrap()));
    }
}

#[test]
fn lmr_solves_the_tactics() {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_sized(mb, &[("lmr", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth + 2), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn lmr_with_pvs_solves_the_tactics() {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_sized(mb, &[("lmr", 1), ("pvs", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth + 2), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn lmr_searches_fewer_nodes() {
    for fen in [BENCH[1], BENCH[3]] {
        let off = nodes_at(&mut searcher_with(&[("lmr", 0)]), fen, 8);
        let on = nodes_at(&mut searcher_with(&[("lmr", 1)]), fen, 8);
        assert!(on < off, "{fen}: {on} >= {off}");
    }
}

#[test]
fn lmr_never_reduces_into_quiescence_or_below() {
    let mut s = searcher_with(&[("lmr", 1), ("lmr_base", 200), ("lmr_div", 100)]);
    let mut p = Position::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1").unwrap();
    let r = s.search(&mut p, &Limits::depth(3), &mut |_, _| {});
    assert_eq!(r.depth, 3);
    assert!(p.legal_moves().contains(&r.best_move.unwrap()));
}

#[test]
fn lmr_table_follows_its_parameters() {
    let n = |lmr, base| nodes_at(&mut searcher_with(&[("lmr", lmr), ("lmr_base", base)]), BENCH[1], 8);
    assert_ne!(n(1, 75), n(1, 150));
    assert_eq!(n(0, 75), n(0, 150));
}

#[test]
fn lmr_cut_off_mid_search_returns_the_last_completed_iteration() {
    for limit in [5_000u64, 10_000, 20_000, 40_000] {
        for pvs in [0, 1] {
            let mut p = Position::from_fen(BENCH[1]).unwrap();
            let l = Limits { depth: None, nodes: Some(limit), soft_ms: None, hard_ms: None, ponder: None };
            let mut last = None;
            let r = searcher_with(&[("lmr", 1), ("pvs", pvs)]).search(&mut p, &l, &mut |r, _| last = r.best_move);
            assert!(r.nodes >= limit, "not cut off at {limit}: {}", r.nodes);
            assert!(last.is_some());
            assert_eq!(r.best_move, last);
            assert!(p.legal_moves().contains(&r.best_move.unwrap()));
        }
    }
}

#[test]
fn lmr_table_is_rebuilt_when_its_parameters_change() {
    // A searcher whose table was changed and changed back matches one that never was.
    let mut changed = searcher_with(&[("lmr", 1), ("lmr_base", 150)]);
    assert!(changed.set_param("lmr_base", 75));
    let a = nodes_at(&mut changed, BENCH[3], 7);
    let b = nodes_at(&mut searcher_with(&[("lmr", 1)]), BENCH[3], 7);
    assert_eq!(a, b);
}

#[test]
fn see_solves_the_tactics() {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_sized(mb, &[("see", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn see_keeps_the_quiescence_test() {
    let mut p = Position::from_fen("4k3/8/4p3/3p4/8/8/8/3QK3 w - - 0 1").unwrap();
    let r = searcher_with(&[("see", 1)]).search(&mut p, &Limits::depth(1), &mut |_, _| {});
    assert_ne!(p.move_to_uci(r.best_move.unwrap()), "d1d5");
}

#[test]
fn see_searches_fewer_quiescence_nodes() {
    let off = nodes_at(&mut searcher_with(&[("see", 0)]), BENCH[1], 7);
    let on = nodes_at(&mut searcher_with(&[("see", 1)]), BENCH[1], 7);
    assert!(on < off, "{on} >= {off}");
}

#[test]
fn aspiration_solves_the_tactics() {
    for &(fen, depth, mv, mb) in TACTICS {
        let mut s = searcher_sized(mb, &[("aspiration", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn aspiration_gives_the_same_score_and_depth() {
    for fen in BENCH {
        let run = |asp| {
            let mut p = Position::from_fen(fen).unwrap();
            let r = searcher_with(&[("aspiration", asp)]).search(&mut p, &Limits::depth(8), &mut |_, _| {});
            (r.score, r.depth)
        };
        assert_eq!(run(1), run(0), "{fen}");
    }
}

#[test]
fn aspiration_finds_a_mate_that_appears_late() {
    let mut p = Position::from_fen("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - - 0 1").unwrap();
    let mut s = searcher_with(&[("aspiration", 1), ("asp_window", 5)]);
    let r = s.search(&mut p, &Limits::depth(8), &mut |_, _| {});
    assert_eq!(r.score, MATE - 3);
    assert_eq!(p.move_to_uci(r.best_move.unwrap()), "d2h6");
}

#[test]
fn aspiration_reports_each_depth_once() {
    for fen in [BENCH[1], BENCH[3]] {
        let mut p = Position::from_fen(fen).unwrap();
        let mut depths = Vec::new();
        searcher_with(&[("aspiration", 1), ("asp_window", 5)])
            .search(&mut p, &Limits::depth(8), &mut |r, _| depths.push(r.depth));
        assert_eq!(depths, (1..=8).collect::<Vec<u32>>(), "{fen}");
    }
}

#[test]
fn aspiration_cut_off_in_a_retry_keeps_the_last_completed_move() {
    for limit in [5_000u64, 10_000, 30_000, 60_000] {
        for fen in [BENCH[1], BENCH[3]] {
            let mut p = Position::from_fen(fen).unwrap();
            let l = Limits { depth: None, nodes: Some(limit), soft_ms: None, hard_ms: None, ponder: None };
            let mut last = None;
            let r = searcher_with(&[("aspiration", 1), ("asp_window", 5)])
                .search(&mut p, &l, &mut |r, _| last = r.best_move);
            assert!(r.nodes >= limit, "not cut off at {limit}: {}", r.nodes);
            assert!(last.is_some());
            assert_eq!(r.best_move, last, "{fen} at {limit}");
            assert!(p.legal_moves().contains(&r.best_move.unwrap()));
        }
    }
}

#[test]
fn cont_hist_solves_the_tactics() {
    solves_tactics(&[("cont_hist", 1)], 0);
}

#[test]
fn cont_hist_mates_exactly() {
    mates_exactly(&[("cont_hist", 1)], 0);
}

#[test]
fn cont_hist_accumulators_match_refresh() {
    accumulators_match(&[("cont_hist", 1)]);
}

#[test]
fn cont_hist_changes_the_node_count() {
    let mut on5 = ON5.to_vec();
    let off = nodes_at(&mut searcher_with(&on5), BENCH[1], 8);
    on5.push(("cont_hist", 1));
    assert_ne!(nodes_at(&mut searcher_with(&on5), BENCH[1], 8), off);
}

#[test]
fn cont_hist_a_reused_searcher_matches_a_fresh_one_after_new_game() {
    let mut on5 = ON5.to_vec();
    on5.push(("cont_hist", 1));
    let mut reused = searcher_with(&on5);
    for (i, fen) in TACTICAL.iter().enumerate() {
        reused.new_game();
        let fresh = run(&mut searcher_with(&on5), fen, 4);
        assert_eq!(run(&mut reused, fen, 4), fresh, "position {i}");
    }
}

#[test]
fn history_malus_solves_the_tactics() {
    solves_tactics(&[("history_malus", 1)], 0);
}

#[test]
fn history_malus_mates_exactly() {
    mates_exactly(&[("history_malus", 1)], 0);
}

#[test]
fn history_malus_accumulators_match_refresh() {
    accumulators_match(&[("history_malus", 1)]);
}

#[test]
fn history_malus_changes_the_node_count() {
    let mut on5 = ON5.to_vec();
    let off = nodes_at(&mut searcher_with(&on5), BENCH[1], 8);
    on5.push(("history_malus", 1));
    assert_ne!(nodes_at(&mut searcher_with(&on5), BENCH[1], 8), off);
}

#[test]
fn history_malus_with_cont_hist_a_reused_searcher_matches_a_fresh_one_after_new_game() {
    let mut on5 = ON5.to_vec();
    on5.extend([("history_malus", 1), ("cont_hist", 1)]);
    let mut reused = searcher_with(&on5);
    for (i, fen) in TACTICAL.iter().enumerate() {
        reused.new_game();
        let fresh = run(&mut searcher_with(&on5), fen, 4);
        assert_eq!(run(&mut reused, fen, 4), fresh, "position {i}");
    }
}

#[test]
fn iir_solves_the_tactics() {
    solves_tactics(&[("iir", 1)], 0);
}

#[test]
fn iir_mates_exactly() {
    mates_exactly(&[("iir", 1)], 0);
}

#[test]
fn iir_accumulators_match_refresh() {
    accumulators_match(&[("iir", 1)]);
}

#[test]
fn iir_changes_the_node_count() {
    let mut on5 = ON5.to_vec();
    let off = nodes_at(&mut searcher_with(&on5), BENCH[1], 8);
    on5.push(("iir", 1));
    assert_ne!(nodes_at(&mut searcher_with(&on5), BENCH[1], 8), off);
}

#[test]
fn iir_reaches_the_requested_depth_with_an_empty_table() {
    let mut s = searcher_with(&[ON5.as_slice(), &[("iir", 1)]].concat());
    let mut p = Position::from_fen(BENCH[1]).unwrap();
    let r = s.search(&mut p, &Limits::depth(6), &mut |_, _| {});
    assert_eq!(r.depth, 6);
    assert!(p.legal_moves().contains(&r.best_move.unwrap()));
}

#[test]
fn razoring_solves_the_tactics() {
    solves_tactics(&[("razoring", 1)], 0);
}

#[test]
fn razoring_mates_exactly() {
    mates_exactly(&[("razoring", 1)], 0);
}

#[test]
fn razoring_accumulators_match_refresh() {
    accumulators_match(&[("razoring", 1)]);
}

#[test]
fn razoring_searches_fewer_nodes() {
    fewer_nodes(&[("razoring", 1)]);
}

#[test]
fn probcut_solves_the_tactics() {
    solves_tactics(&[("probcut", 1)], 0);
}

#[test]
fn probcut_mates_exactly() {
    mates_exactly(&[("probcut", 1)], 0);
}

#[test]
fn probcut_accumulators_match_refresh() {
    accumulators_match(&[("probcut", 1)]);
}

#[test]
fn probcut_searches_fewer_nodes() {
    fewer_nodes(&[("probcut", 1)]);
}

#[test]
fn singular_solves_the_tactics() {
    solves_tactics(&[("singular", 1), ("se_min_depth", 6)], 0);
}

#[test]
fn singular_mates_exactly() {
    mates_exactly(&[("singular", 1), ("se_min_depth", 6)], 0);
}

#[test]
fn singular_accumulators_match_refresh() {
    accumulators_match(&[("singular", 1), ("se_min_depth", 6)]);
}

#[test]
fn singular_completes_depth_10_on_the_bench_positions() {
    for fen in BENCH {
        let mut p = Position::from_fen(fen).unwrap();
        let r = searcher_with(&[ON5.as_slice(), &[("singular", 1), ("se_min_depth", 6)]].concat())
            .search(&mut p, &Limits::depth(10), &mut |_, _| {});
        assert_eq!(r.depth, 10, "{fen}");
    }
}

#[test]
fn singular_pv_is_legal_and_starts_with_the_best_move() {
    let mut p = Position::from_fen(BENCH[1]).unwrap();
    let r = searcher_with(&[ON5.as_slice(), &[("singular", 1), ("se_min_depth", 6)]].concat())
        .search(&mut p, &Limits::depth(10), &mut |_, _| {});
    assert_eq!(r.pv[0], r.best_move.unwrap());
    for m in &r.pv {
        assert!(p.legal_moves().contains(m));
        p.play(*m);
    }
}

#[test]
fn singular_changes_the_node_count() {
    let off = nodes_at(&mut searcher_with(&ON5), BENCH[1], 10);
    let on = nodes_at(
        &mut searcher_with(&[ON5.as_slice(), &[("singular", 1), ("se_min_depth", 6)]].concat()),
        BENCH[1],
        10,
    );
    assert_ne!(on, off);
}

// All eight newer techniques together.

/// The eight newer switches, on. `se_min_depth` is lowered to 6 (as in the singular tests) so
/// that singular extensions actually fire at the depths these tests search.
const EIGHT: [(&str, i32); 9] = [
    ("rfp", 1),
    ("lmp", 1),
    ("futility", 1),
    ("cont_hist", 1),
    ("iir", 1),
    ("razoring", 1),
    ("singular", 1),
    ("probcut", 1),
    ("se_min_depth", 6),
];

/// `ON5` and `EIGHT`: all thirteen switches on (with `se_min_depth` at 6).
fn all13() -> Vec<(&'static str, i32)> {
    ON5.iter().chain(EIGHT.iter()).copied().collect()
}

#[test]
fn all_new_switches_solve_the_tactics() {
    // Two plies deeper than the single-technique tests: stacked pruning may need a little more
    // depth to see the same move (the spec allows up to two).
    solves_tactics(&EIGHT, 2);
}

#[test]
fn all_new_switches_mate_exactly() {
    // Two plies deeper, as above; the asserted mate distances are unchanged.
    mates_exactly(&EIGHT, 2);
}

#[test]
fn all_new_switches_accumulators_match_refresh() {
    accumulators_match(&EIGHT);
}

#[test]
fn all_new_switches_complete_depth_10() {
    for fen in BENCH {
        let mut p = Position::from_fen(fen).unwrap();
        let r = searcher_with(&all13()).search(&mut p, &Limits::depth(10), &mut |_, _| {});
        assert_eq!(r.depth, 10, "{fen}");
    }
}

#[test]
fn all_new_switches_cut_off_mid_search_return_the_last_completed_iteration() {
    for limit in [5_000u64, 10_000, 20_000, 40_000] {
        let mut p = Position::from_fen(BENCH[1]).unwrap();
        let l = Limits { depth: None, nodes: Some(limit), soft_ms: None, hard_ms: None, ponder: None };
        let mut last = None;
        let r = searcher_with(&all13()).search(&mut p, &l, &mut |r, _| last = r.best_move);
        assert!(r.nodes >= limit, "not cut off at {limit}: {}", r.nodes);
        assert!(last.is_some());
        assert_eq!(r.best_move, last);
        assert!(p.legal_moves().contains(&r.best_move.unwrap()));
    }
}

#[test]
fn all_new_switches_a_reused_searcher_matches_a_fresh_one() {
    let mut reused = searcher_with(&all13());
    for (i, fen) in TACTICAL.iter().enumerate() {
        reused.new_game();
        let fresh = run(&mut searcher_with(&all13()), fen, 4);
        assert_eq!(run(&mut reused, fen, 4), fresh, "position {i}");
    }
}

#[test]
fn adaptive_fixed_and_disabled_searches_agree() {
    for limits in [Limits::depth(5), Limits { nodes: Some(8192), ..Limits::default() }] {
        let run = |settings: &[(&str, i32)]| {
            let r = searcher_with(settings).search(&mut Position::startpos(), &limits, &mut |_, _| {});
            (r.nodes, r.score, r.pv)
        };
        assert_eq!(run(&[]), run(&[("adapt_time", 0)]));
        assert_eq!(run(&[]), run(&[("adapt_time", 1)]));
    }
}
