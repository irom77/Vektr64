//! A2.6A offline entry probes and fresh fixed-budget searches.
use std::{io, sync::Arc, time::Instant};
use vektr::{
    nnue::Network,
    position::Position,
    search::{Limits, Searcher},
    INF,
};

fn main() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 3 {
        return Err(
            "expected NET Q0|Q1|Q2|discovered|double|few|safe|full|captures|cover|exchange|uncover audit|probe|depth=D|NODES".into(),
        );
    }
    let mut s = Searcher::new(16);
    s.set_network(Arc::new(Network::load(&args[0])?));
    let audit = args[2] == "audit";
    match args[1].as_str() {
        "Q0" | "Q1" => s.screen_q(args[1] == "Q1", audit),
        "Q2" | "discovered" | "double" | "few" | "safe" => s.screen_checks(&args[1], audit)?,
        mode => s.screen_captures(mode, audit)?,
    }
    let mut pos = Position::startpos();
    let mut history = String::new();
    io::stdin()
        .read_line(&mut history)
        .map_err(|e| e.to_string())?;
    for m in history.split_whitespace() {
        s.play_boundary_move(&mut pos, m)?;
    }
    if matches!(args[2].as_str(), "probe" | "audit") {
        let (raw, score, pv) = s.boundary(&mut pos, -INF, INF);
        println!("probe {raw} {score} {}", pv.join(" "));
    } else {
        let limits = if let Some(d) = args[2].strip_prefix("depth=") {
            assert!(s.set_param("aspiration", 0));
            Limits::depth(d.parse().ok().filter(|v| *v > 0).ok_or("bad depth")?)
        } else {
            Limits {
                nodes: Some(args[2].parse().ok().filter(|v| *v > 0).ok_or("bad limit")?),
                ..Limits::default()
            }
        };
        let mut completed = 0;
        let start = Instant::now();
        let r = s.search(&mut pos, &limits, &mut |r, _| completed = r.nodes);
        let us = start.elapsed().as_micros();
        print!(
            "search {} {} {} {} {us}",
            r.depth, r.score, completed, r.nodes
        );
        for m in r.pv {
            print!(" {}", pos.move_to_uci(m));
            pos.play(m);
        }
        println!();
    }
    let (entries, hits) = s.boundary_counts();
    println!("stats {} {entries} {hits}", s.screen_counts().0);
    Ok(())
}
