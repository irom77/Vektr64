//! Offline parity checks and single-thread throughput probes for A1.6C.5.
use std::hint::black_box;
use std::io::{self, BufRead};
use std::sync::Arc;
use std::time::Instant;
use vektr::nnue::{parse_fen, Accumulator, Network};
use vektr::position::Position;
use vektr::search::{Limits, Searcher};

fn main() -> Result<(), String> {
    let args: Vec<_> = std::env::args().collect();
    if args.len() != 3 {
        return Err("usage: precision check|bench network.vknn".into());
    }
    let net = Arc::new(Network::load(&args[2])?);
    if args[1] == "check" {
        for line in io::stdin().lock().lines() {
            let board = parse_fen(&line.map_err(|e| e.to_string())?)?;
            let acc = Accumulator::refresh(&net, &board);
            let stm = board.side_to_move();
            let value = net.evaluate(&acc, stm);
            assert_eq!(value, net.evaluate_scalar(&acc, stm));
            println!("{value}");
        }
        return Ok(());
    }
    if args[1] != "bench" {
        return Err("expected check or bench".into());
    }
    let positions = vektr::bench::POSITIONS;
    let cases = positions.map(|fen| {
        let board = parse_fen(fen).unwrap();
        (Accumulator::refresh(&net, &board), board.side_to_move())
    });
    let eval = |rounds| {
        for _ in 0..rounds {
            for (acc, stm) in &cases {
                black_box(net.evaluate(black_box(acc), *stm));
            }
        }
    };
    eval(10000);
    let start = Instant::now();
    eval(500000);
    let eval_ns = start.elapsed().as_nanos();
    let mut search_ns = 0;
    let mut nodes = 0;
    let mut signature = Vec::new();
    for fen in positions {
        let mut pos = Position::from_fen(fen)?;
        let mut searcher = Searcher::new(16);
        searcher.set_network(net.clone());
        let limits = Limits { nodes: Some(150000), ..Limits::default() };
        let start = Instant::now();
        let result = searcher.search(&mut pos, &limits, &mut |_, _| {});
        search_ns += start.elapsed().as_nanos();
        nodes += result.nodes;
        signature.push(format!("{}:{}:{}", result.depth, result.score, result.best_move.unwrap()));
    }
    println!("{} {eval_ns} {nodes} {search_ns} {}", 500000 * positions.len(), signature.join(","));
    Ok(())
}
