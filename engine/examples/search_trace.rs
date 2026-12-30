//! Single fresh, fixed-node or fixed-depth search. Input is one line of UCI history from startpos.
use std::io;
use std::sync::Arc;
use vektr::{
    nnue::Network,
    position::Position,
    search::{Limits, Searcher},
};

fn main() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() < 2 {
        return Err("usage: search_trace NET NODES|depth=D [FIRST_DEPTH LAST_DEPTH MOVE ... [-- ACTION VISIT]]".into());
    }
    let net = Arc::new(Network::load(&args[0])?);
    let limits = match args[1].strip_prefix("depth=") {
        Some(d) => Limits::depth(d.parse().ok().filter(|d| *d > 0).ok_or("invalid depth")?),
        None => Limits {
            nodes: Some(
                args[1]
                    .parse()
                    .ok()
                    .filter(|n| *n > 0)
                    .ok_or("invalid nodes")?,
            ),
            ..Limits::default()
        },
    };
    let mut pos = Position::startpos();
    let mut history = String::new();
    io::stdin()
        .read_line(&mut history)
        .map_err(|e| e.to_string())?;
    for mv in history.split_whitespace() {
        pos.play_uci(mv)?;
    }
    let mut search = Searcher::new(16);
    search.set_network(net);
    if args.len() > 2 {
        #[cfg(not(feature = "search-trace"))]
        return Err("build with --features search-trace".into());
        #[cfg(feature = "search-trace")]
        {
            if args.len() < 5 {
                return Err("expected depth range and a legal path".into());
            }
            let first = args[2].parse().map_err(|_| "invalid first depth")?;
            let last = args[3].parse().map_err(|_| "invalid last depth")?;
            let end = args.iter().position(|a| a == "--").unwrap_or(args.len());
            if end < 5 {
                return Err("missing path".into());
            }
            search.trace_path(&pos, first, last, &args[4..end])?;
            if end < args.len() {
                match &args[end + 1..] {
                    [mode, first, policy, specs @ ..] if mode == "defenses" => {
                        search.defenses(
                            &pos,
                            first.parse().map_err(|_| "invalid first iteration")?,
                            policy,
                            specs,
                        )?;
                    }
                    [mode, policy, floor, scope, rest @ ..] if mode == "verify" => {
                        search.verify_replies(
                            policy,
                            floor.parse().map_err(|_| "invalid depth")?,
                            scope,
                        )?;
                        if let [writer, tail @ ..] = rest {
                            let change = match tail {
                                [] => None,
                                [kind, ply, start] => Some((
                                    kind.as_str(),
                                    ply.parse().map_err(|_| "invalid ply")?,
                                    start.parse().map_err(|_| "invalid visit")?,
                                )),
                                _ => return Err("invalid source".into()),
                            };
                            search.trace_source(
                                writer.parse().map_err(|_| "invalid writer")?,
                                change,
                            )?;
                        }
                    }
                    [mode, writer, rest @ ..] if mode == "source" => {
                        let change = match rest {
                            [] => None,
                            [kind, ply, start] => Some((
                                kind.as_str(),
                                ply.parse().map_err(|_| "invalid action ply")?,
                                start.parse().map_err(|_| "invalid visit")?,
                            )),
                            _ => {
                                return Err("expected source WRITER_PLY [lmr|rfp PLY START]".into())
                            }
                        };
                        search.trace_source(
                            writer.parse().map_err(|_| "invalid writer ply")?,
                            change,
                        )?;
                    }
                    [mode] if mode == "origin" => search.observe_origin(&pos),
                    [mode] if mode == "order" => search.observe_order(),
                    [mode] if mode == "no-lmr" => assert!(search.set_param("lmr", 0)),
                    [mode, visit, specs @ ..] if mode == "replay" => {
                        search.replay_moves(
                            pos.clone(),
                            &args[4..end],
                            visit.parse().map_err(|_| "invalid parent")?,
                            specs,
                        )?;
                    }
                    [mode, visit] => {
                        let start = if visit == "all" {
                            None
                        } else {
                            Some(visit.parse().map_err(|_| "invalid visit")?)
                        };
                        search.intervene(mode, start)?;
                    }
                    _ => return Err("expected -- ACTION START|all or -- no-lmr".into()),
                }
            }
        }
    }
    let root = pos.clone();
    // Fresh leaf checks start every iteration with a full root window.
    if limits.depth.is_some() && args.len() == 2 {
        assert!(search.set_param("aspiration", 0));
    }
    let result = search.search(&mut pos, &limits, &mut |r, _| {
        let mut walk = root.clone();
        let mut pv = Vec::new();
        for &mv in &r.pv {
            pv.push(walk.move_to_uci(mv));
            walk.play(mv);
        }
        println!(
            "iteration {} {} {} {}",
            r.depth,
            r.nodes,
            r.score,
            pv.join(" ")
        );
    });
    println!("total {} {} {}", result.nodes, result.depth, result.score);
    Ok(())
}
