//! A2.5 offline comparison, one fresh search per process.
use std::{io, sync::Arc, time::Instant};
use vektr::{
    nnue::Network,
    position::Position,
    search::{Limits, Searcher},
};

fn main() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 3 {
        return Err("expected NET base|selective NODES|Nms".into());
    }
    let mut s = Searcher::new(16);
    s.set_network(Arc::new(Network::load(&args[0])?));
    s.screen_lmr(match args[1].as_str() {
        "base" => false,
        "selective" => true,
        _ => return Err("unknown mode".into()),
    });
    let mut pos = Position::startpos();
    let mut line = String::new();
    io::stdin()
        .read_line(&mut line)
        .map_err(|e| e.to_string())?;
    for m in line.split_whitespace() {
        pos.play_uci(m)?;
    }
    let n = args[2]
        .trim_end_matches("ms")
        .parse::<u64>()
        .ok()
        .filter(|&v| v > 0)
        .ok_or("bad limit")?;
    let mut limits = Limits::default();
    if args[2].ends_with("ms") {
        limits.hard_ms = Some(n)
    } else {
        limits.nodes = Some(n)
    }
    let mut completed = 0;
    let start = Instant::now();
    let result = s.search(&mut pos, &limits, &mut |r, _| completed = r.nodes);
    let us = start.elapsed().as_micros();
    let (q, restored) = s.screen_counts();
    print!(
        "result {} {} {} {} {q} {restored} {us}",
        result.depth, result.score, completed, result.nodes
    );
    for mv in result.pv {
        print!(" {}", pos.move_to_uci(mv));
        pos.play(mv);
    }
    println!();
    Ok(())
}
