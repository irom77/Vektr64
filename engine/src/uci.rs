//! The UCI protocol loop: text commands in, moves out.

use std::collections::VecDeque;
use std::io::{BufRead, Write};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Mutex};

use cozy_chess::Color;

use crate::nnue::Network;
use crate::params::{self, Params};
use crate::position::Position;
use crate::search::{Limits, Ponder, SearchResult};
use crate::smp::Pool;
use crate::time::{self, Clock};
use crate::{MATE, MAX_PLY};

/// The commit this engine was built from (see `build.rs`).
const COMMIT: &str = env!("VEKTR_COMMIT");
const AUTHOR: &str = "Irek Romaniuk";
const DEFAULT_HASH_MB: usize = 64;
const DEFAULT_OVERHEAD_MS: i64 = 100;

/// The UCI name, "Vektr64 <release> (<commit>)". The release is the number the manifest gave this
/// version when it was promoted; without one, the crate version.
fn name(release: Option<&str>) -> String {
    let release = release.map(str::trim).filter(|r| !r.is_empty());
    format!("Vektr64 {} ({COMMIT})", release.unwrap_or(env!("CARGO_PKG_VERSION")))
}

/// The release `vektr-ops sync` writes beside a champion's binary (`builds/<id>/release`). Read
/// at each start, as the bot starts the engine afresh for every game.
fn release_beside_binary() -> Option<String> {
    let exe = std::env::current_exe().ok()?; // symlinks resolved: builds/<id>/vektr
    std::fs::read_to_string(exe.parent()?.join("release")).ok()
}

enum Msg {
    Line(String),
    /// Input closed.
    Eof,
    /// The search thread finished and hands the pool back.
    Done(Box<Pool>),
}

type Out = Arc<Mutex<Box<dyn Write + Send>>>;

fn say(out: &Out, line: &str) {
    let mut out = out.lock().unwrap();
    // The GUI going away is not something the engine can report or recover from.
    let _ = writeln!(out, "{line}");
    let _ = out.flush();
}

/// `cp X` for ordinary scores, `mate N` (in moves) for forced mates.
fn format_score(score: i32) -> String {
    if score.abs() >= MATE - MAX_PLY as i32 {
        let moves = (MATE - score.abs() + 1) / 2;
        format!("mate {}", if score > 0 { moves } else { -moves })
    } else {
        format!("cp {score}")
    }
}

fn info_line(pos: &Position, r: &SearchResult, ms: u64) -> String {
    let mut line = format!(
        "info depth {} score {} nodes {} nps {} time {} pv",
        r.depth,
        format_score(r.score),
        r.nodes,
        r.nodes * 1000 / ms.max(1),
        ms
    );
    let mut walk = pos.clone();
    for &mv in &r.pv {
        line.push(' ');
        line.push_str(&walk.move_to_uci(mv));
        walk.play(mv);
    }
    line
}

struct Engine {
    out: Out,
    tx: Sender<Msg>,
    rx: Receiver<Msg>,
    /// Lines that arrived while waiting for a search to finish.
    backlog: VecDeque<String>,
    pos: Position,
    /// `None` while the search thread has it.
    searcher: Option<Box<Pool>>,
    stop: Arc<AtomicBool>,
    /// The running `go ponder` search's state, for `ponderhit`.
    ponder: Option<Arc<Ponder>>,
    overhead_ms: i64,
    /// Mirror of the pool's parameters, used for time allocation.
    params: Params,
    net: Arc<Network>,
    input_closed: bool,
}

impl Engine {
    fn new(output: Box<dyn Write + Send>, tx: Sender<Msg>, rx: Receiver<Msg>) -> Engine {
        let searcher = Pool::new(DEFAULT_HASH_MB);
        Engine {
            out: Arc::new(Mutex::new(output)),
            tx,
            rx,
            backlog: VecDeque::new(),
            pos: Position::startpos(),
            stop: searcher.stop_flag(),
            searcher: Some(Box::new(searcher)),
            ponder: None,
            overhead_ms: DEFAULT_OVERHEAD_MS,
            params: Params::default(),
            net: Network::embedded(),
            input_closed: false,
        }
    }

    /// Blocks until the search thread, if any, hands the searcher back.
    fn wait_for_search(&mut self) {
        while self.searcher.is_none() {
            match self.rx.recv() {
                Ok(Msg::Done(s)) => self.searcher = Some(s),
                Ok(Msg::Line(l)) => self.backlog.push_back(l),
                Ok(Msg::Eof) | Err(_) => {
                    self.input_closed = true;
                    self.stop.store(true, Ordering::Relaxed);
                }
            }
        }
    }

    fn stop_search(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        self.wait_for_search();
    }

    fn set_position(&mut self, args: &[&str]) -> Result<(), String> {
        let moves_at = args.iter().position(|&t| t == "moves").unwrap_or(args.len());
        let mut pos = match args.first() {
            Some(&"startpos") => Position::startpos(),
            Some(&"fen") => Position::from_fen(&args[1..moves_at].join(" "))?,
            _ => return Err("position needs 'startpos' or 'fen'".to_string()),
        };
        for mv in args.iter().skip(moves_at + 1) {
            pos.play_uci(mv)?;
        }
        self.pos = pos;
        Ok(())
    }

    fn set_option(&mut self, args: &[&str]) {
        let value_at = args.iter().position(|&t| t == "value").unwrap_or(args.len());
        let name = args.get(1..value_at).unwrap_or(&[]).join(" ").to_lowercase();
        let value = args.get(value_at + 1..).unwrap_or(&[]).join(" ");
        match name.as_str() {
            "hash" => {
                if let (Ok(mb), Some(pool)) = (value.parse::<usize>(), self.searcher.as_mut()) {
                    pool.set_hash(mb.clamp(1, 4096));
                    self.stop = pool.stop_flag();
                }
            }
            "threads" => {
                if let (Ok(n), Some(pool)) = (value.parse::<usize>(), self.searcher.as_mut()) {
                    pool.set_threads(n.clamp(1, 64));
                    self.stop = pool.stop_flag();
                }
            }
            "ponder" => {}
            "evalfile" => match Network::load(&value) {
                Ok(net) => {
                    let net = Arc::new(net);
                    if let Some(s) = self.searcher.as_mut() {
                        s.set_network(net.clone());
                    }
                    self.net = net;
                }
                Err(e) => say(&self.out, &format!("info string error: {e}")),
            },
            "move overhead" => {
                if let Ok(ms) = value.parse::<i64>() {
                    self.overhead_ms = ms.clamp(0, 5000);
                }
            }
            other => {
                if let Ok(n) = value.trim().parse::<i32>() {
                    if self.params.set(other, n) {
                        if let (Some(s), Some(v)) = (self.searcher.as_mut(), self.params.get(other)) {
                            s.set_param(other, v);
                        }
                    }
                }
            }
        }
    }

    fn limits(&self, args: &[&str]) -> Limits {
        let mut limits = Limits::infinite();
        let (mut wtime, mut btime, mut winc, mut binc) = (None, None, 0, 0);
        let (mut moves_to_go, mut movetime) = (None, None);
        let mut it = args.iter();
        while let Some(&key) = it.next() {
            let mut num = || it.next().and_then(|v| v.parse::<i64>().ok());
            match key {
                "wtime" => wtime = num(),
                "btime" => btime = num(),
                "winc" => winc = num().unwrap_or(0),
                "binc" => binc = num().unwrap_or(0),
                "movestogo" => moves_to_go = num().map(|n| n.clamp(1, 1000) as u32),
                "movetime" => movetime = num(),
                "ponder" => limits.ponder = Some(Arc::new(Ponder::new())),
                "depth" => limits.depth = num().map(|n| n.clamp(1, MAX_PLY as i64) as u32),
                "nodes" => limits.nodes = num().map(|n| n.max(1) as u64),
                _ => {}
            }
        }
        let (remaining, inc) = match self.pos.board.side_to_move() {
            Color::White => (wtime, winc),
            Color::Black => (btime, binc),
        };
        let budget = if let Some(ms) = movetime {
            Some(time::fixed(ms, self.overhead_ms))
        } else {
            remaining.map(|remaining_ms| {
                time::allocate(&Clock { remaining_ms, inc_ms: inc, moves_to_go }, self.overhead_ms, &self.params)
            })
        };
        if let Some((soft, hard)) = budget {
            limits.soft_ms = Some(soft);
            limits.hard_ms = Some(hard);
        }
        limits
    }

    fn go(&mut self, args: &[&str]) {
        let limits = self.limits(args);
        self.ponder = limits.ponder.clone();
        let mut searcher = self.searcher.take().expect("go is only called when idle");
        let mut pos = self.pos.clone();
        let out = self.out.clone();
        let tx = self.tx.clone();
        let stop = self.stop.clone();
        // Cleared here, not in the search thread, so a `stop` sent right after
        // `go` cannot be lost.
        self.stop.store(false, Ordering::Relaxed);
        std::thread::spawn(move || {
            let root = pos.clone();
            let result =
                searcher.search(&mut pos, &limits, &mut |r, ms| say(&out, &info_line(&root, r, ms)));
            // A search that ends while pondering must not answer before the GUI says whether
            // the guess was right (`ponderhit`) or wrong (`stop`).
            if let Some(p) = &limits.ponder {
                while p.is_pondering() && !stop.load(Ordering::Relaxed) {
                    std::thread::sleep(std::time::Duration::from_millis(1));
                }
            }
            let best = result.best_move.map_or("0000".to_string(), |mv| root.move_to_uci(mv));
            let ponder = searcher.ponder_move(&root, &result).map(|mv| {
                let mut after = root.clone();
                after.play(result.best_move.expect("a ponder move follows a best move"));
                after.move_to_uci(mv)
            });
            match ponder {
                Some(p) => say(&out, &format!("bestmove {best} ponder {p}")),
                None => say(&out, &format!("bestmove {best}")),
            }
            let _ = tx.send(Msg::Done(searcher));
        });
    }

    /// Handles one command. Returns false when the engine should exit.
    fn handle(&mut self, line: &str) -> bool {
        let tokens: Vec<&str> = line.split_whitespace().collect();
        let Some(&command) = tokens.first() else { return true };
        let args = &tokens[1..];
        match command {
            "uci" => {
                say(&self.out, &format!("id name {}", name(release_beside_binary().as_deref())));
                say(&self.out, &format!("id author {AUTHOR}"));
                say(
                    &self.out,
                    &format!("option name Hash type spin default {DEFAULT_HASH_MB} min 1 max 4096"),
                );
                say(
                    &self.out,
                    &format!(
                        "option name Move Overhead type spin default {DEFAULT_OVERHEAD_MS} min 0 max 5000"
                    ),
                );
                say(&self.out, "option name EvalFile type string default <embedded>");
                say(&self.out, "option name Ponder type check default false");
                say(&self.out, "option name Threads type spin default 1 min 1 max 64");
                for (name, default, lo, hi) in params::spec() {
                    say(
                        &self.out,
                        &format!("option name {name} type spin default {default} min {lo} max {hi}"),
                    );
                }
                say(&self.out, "uciok");
            }
            "ponderhit" => {
                if let Some(p) = &self.ponder {
                    p.hit();
                }
            }
            "isready" => say(&self.out, "readyok"),
            "stop" => self.stop_search(),
            "quit" => {
                self.stop_search();
                return false;
            }
            "ucinewgame" => {
                self.stop_search();
                if let Some(s) = self.searcher.as_mut() {
                    s.new_game();
                }
            }
            "setoption" => {
                self.stop_search();
                self.set_option(args);
            }
            "position" => {
                self.stop_search();
                if let Err(e) = self.set_position(args) {
                    say(&self.out, &format!("info string error: {e}"));
                }
            }
            "go" => {
                self.stop_search();
                self.go(args);
            }
            _ => say(&self.out, &format!("info string error: unknown command {command}")),
        }
        true
    }
}

/// Runs the UCI loop until `quit` is read or the input ends.
pub fn run(input: impl BufRead + Send + 'static, output: impl Write + Send + 'static) {
    let (tx, rx) = channel();
    let reader_tx = tx.clone();
    std::thread::spawn(move || {
        for line in input.lines() {
            let Ok(line) = line else { break };
            if reader_tx.send(Msg::Line(line)).is_err() {
                return;
            }
        }
        let _ = reader_tx.send(Msg::Eof);
    });

    let mut engine = Engine::new(Box::new(output), tx, rx);

    loop {
        let line = if let Some(line) = engine.backlog.pop_front() {
            line
        } else if engine.input_closed {
            break;
        } else {
            match engine.rx.recv() {
                Ok(Msg::Line(line)) => line,
                Ok(Msg::Done(s)) => {
                    engine.searcher = Some(s);
                    continue;
                }
                Ok(Msg::Eof) | Err(_) => break,
            }
        };
        if !engine.handle(&line) {
            return;
        }
    }
    engine.stop_search();
}

#[cfg(test)]
mod tests {
    use super::*;

    fn engine() -> Engine {
        let (tx, rx) = channel();
        Engine::new(Box::new(std::io::sink()), tx, rx)
    }

    #[test]
    fn name_carries_the_release_and_the_commit() {
        assert_eq!(name(Some("0.7.0")), format!("Vektr64 0.7.0 ({COMMIT})"));
        let fallback = format!("Vektr64 {} ({COMMIT})", env!("CARGO_PKG_VERSION"));
        assert_eq!(name(None), fallback);
        assert_eq!(name(Some("  ")), fallback);
        assert!(!COMMIT.is_empty());
    }

    fn go_limits(e: &Engine) -> (Option<u64>, Option<u64>) {
        let l = e.limits(&["wtime", "60000", "btime", "60000"]);
        (l.soft_ms, l.hard_ms)
    }

    #[test]
    fn a_parameter_survives_a_hash_rebuild() {
        let mut e = engine();
        e.set_option(&["name", "tm_soft_pct", "value", "50"]);
        e.set_option(&["name", "tm_hard_pct", "value", "200"]);
        e.set_option(&["name", "tm_divisor", "value", "20"]);
        e.set_option(&["name", "Hash", "value", "8"]);
        let mut p = Params::default();
        p.tm_soft_pct = 50;
        p.tm_hard_pct = 200;
        p.tm_divisor = 20;
        let (soft, hard) = time::allocate(
            &Clock { remaining_ms: 60_000, inc_ms: 0, moves_to_go: None },
            e.overhead_ms,
            &p,
        );
        assert_eq!(go_limits(&e), (Some(soft), Some(hard)));
        assert_eq!(e.searcher.as_ref().unwrap().params().tm_divisor, 20);
    }

    #[test]
    fn threads_change_keeps_params() {
        let mut e = engine();
        e.set_option(&["name", "tm_divisor", "value", "20"]);
        e.set_option(&["name", "Threads", "value", "3"]);
        e.set_option(&["name", "Hash", "value", "8"]);
        let pool = e.searcher.as_ref().unwrap();
        assert_eq!(pool.params().tm_divisor, 20);
        assert_eq!(pool.threads(), 3);
    }

    #[test]
    fn a_non_numeric_value_changes_nothing() {
        let mut e = engine();
        let before = go_limits(&e);
        e.set_option(&["name", "tm_divisor", "value", "abc"]);
        e.set_option(&["name", "Hash", "value", "8"]);
        assert_eq!(go_limits(&e), before);
        let default = params::spec().iter().find(|s| s.0 == "tm_divisor").unwrap().1;
        assert_eq!(e.searcher.as_ref().unwrap().params().tm_divisor, default);
    }
}
