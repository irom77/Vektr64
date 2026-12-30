use std::io::{Read, Write};
use std::process::{Command, ExitStatus, Stdio};
use std::time::{Duration, Instant};

/// Runs the engine, feeds it `script`, waits `wait_ms`, then closes its input.
/// Fails the test if the engine has not exited three seconds later.
fn session(script: &str, wait_ms: u64) -> (String, ExitStatus) {
    let mut child = Command::new(env!("CARGO_BIN_EXE_vektr"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let mut stdout = child.stdout.take().unwrap();
    let reader = std::thread::spawn(move || {
        let mut out = String::new();
        stdout.read_to_string(&mut out).unwrap();
        out
    });
    // The engine may already have quit; a broken pipe here is not a failure.
    let _ = stdin.write_all(script.as_bytes());
    let _ = stdin.flush();
    std::thread::sleep(Duration::from_millis(wait_ms));
    drop(stdin);
    let deadline = Instant::now() + Duration::from_secs(3);
    let status = loop {
        if let Some(status) = child.try_wait().unwrap() {
            break status;
        }
        if Instant::now() > deadline {
            child.kill().unwrap();
            panic!("engine did not exit within 3 seconds of its input closing");
        }
        std::thread::sleep(Duration::from_millis(10));
    };
    (reader.join().unwrap(), status)
}

#[test]
fn handshake() {
    let (out, st) = session("uci\nisready\nquit\n", 0);
    assert!(
        out.contains("id name Vektr64")
            && out.contains("option name Hash")
            && out.contains("option name Move Overhead")
            && out.contains("uciok")
            && out.contains("readyok")
    );
    assert!(st.success());
}

#[test]
fn plays_a_legal_reply_with_castling_in_the_move_list() {
    let (out, _) =
        session("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 e1g1\ngo depth 4\n", 500);
    let bm = out.lines().rev().find(|l| l.starts_with("bestmove ")).unwrap();
    let mv = bm.split(' ').nth(1).unwrap();
    let mut p = vektr::position::Position::startpos();
    for m in ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "e1g1"] {
        p.play_uci(m).unwrap();
    }
    assert!(p.play_uci(mv).is_ok());
}

#[test]
fn reports_mate_in_moves() {
    let (out, _) = session("position fen 6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1\ngo depth 4\n", 500);
    assert!(out.contains("score mate 1") && out.contains("bestmove a1a8"));
}

#[test]
fn negative_and_tiny_clocks_still_answer() {
    for go in ["go wtime -20 btime 5000 winc 0 binc 0", "go wtime 3 btime 3", "go movetime 1"] {
        let (out, _) = session(&format!("position startpos\n{go}\n"), 300);
        assert!(out.lines().any(|l| l.starts_with("bestmove ") && !l.contains("0000")), "{go}");
    }
}

#[test]
fn black_uses_its_own_clock() {
    let t = Instant::now();
    let (out, _) =
        session("position startpos moves e2e4\ngo wtime 600000 btime 400 winc 0 binc 0\n", 300);
    assert!(out.contains("bestmove "));
    assert!(t.elapsed().as_millis() < 2000);
}

#[test]
fn stop_ends_an_infinite_search() {
    let (out, _) = session("position startpos\ngo infinite\nisready\nstop\n", 300);
    assert!(out.contains("readyok") && out.contains("bestmove "));
}

#[test]
fn closing_stdin_mid_search_exits() {
    let (_, st) = session("position startpos\ngo infinite\n", 200); // helper enforces exit within 3 s
    assert!(st.success());
}

#[test]
fn quit_mid_search_exits() {
    let (_, st) = session("position startpos\ngo infinite\nquit\n", 100);
    assert!(st.success());
}

#[test]
fn bad_input_does_not_crash() {
    let (out, st) = session(
        "position fen garbage\nposition startpos moves e2e5\nnonsense\nsetoption name Nope value 1\ngo depth 2\n",
        300,
    );
    assert!(out.contains("info string error") && out.contains("bestmove ") && st.success());
}

#[test]
fn checkmated_position_answers_null_move() {
    let (out, _) = session("position fen R5k1/5ppp/8/8/8/8/8/4K3 b - - 0 1\ngo depth 2\n", 300);
    assert!(out.contains("bestmove 0000"));
}

#[test]
fn hash_option_is_applied() {
    let (out, st) =
        session("setoption name Hash value 8\nisready\nposition startpos\ngo depth 5\n", 500);
    assert!(out.contains("readyok") && out.contains("bestmove ") && st.success());
}

#[test]
fn bench_is_deterministic() {
    let run = || {
        String::from_utf8(
            Command::new(env!("CARGO_BIN_EXE_vektr")).args(["bench", "6"]).output().unwrap().stdout,
        )
        .unwrap()
    };
    let (a, b) = (run(), run());
    let nodes = |s: &str| s.lines().last().unwrap().split(' ').next().unwrap().to_string();
    assert!(a.lines().last().unwrap().ends_with(" nps"));
    assert_eq!(nodes(&a), nodes(&b));
}

fn last_cp(out: &str) -> i32 {
    let line = out.lines().rev().find(|l| l.starts_with("info depth") && l.contains(" score cp ")).unwrap();
    let mut it = line.split(' ').skip_while(|&t| t != "cp");
    it.nth(1).unwrap().parse().unwrap()
}

/// The embedded network with its output bias raised by 255 * 64, which moves every
/// evaluation (from the side to move's view) up by 400 centipawns.
fn raised_net_file(tag: &str) -> String {
    let mut bytes = vektr::nnue::DEFAULT_NET.to_vec();
    let n = bytes.len();
    let bias = i32::from_le_bytes(bytes[n - 4..].try_into().unwrap()) + 255 * 64;
    bytes[n - 4..].copy_from_slice(&bias.to_le_bytes());
    let path = std::env::temp_dir().join(format!("vektr-test-{}-{tag}.vknn", std::process::id()));
    std::fs::write(&path, bytes).unwrap();
    path.to_str().unwrap().to_string()
}

#[test]
fn evalfile_is_advertised() {
    let (out, _) = session("uci\nquit\n", 0);
    assert!(out.contains("option name EvalFile type string"));
}

#[test]
fn a_missing_evalfile_is_reported_and_the_engine_still_moves() {
    let (out, _) = session(
        "setoption name EvalFile value /no/such/file\nposition startpos\ngo depth 2\n",
        500,
    );
    assert!(out.lines().any(|l| l.starts_with("info string error")));
    assert!(out.lines().any(|l| l.starts_with("bestmove ") && !l.contains("0000")));
}

#[test]
fn a_truncated_evalfile_is_reported_and_the_engine_still_moves() {
    let path = std::env::temp_dir().join(format!("vektr-test-{}-trunc.vknn", std::process::id()));
    std::fs::write(&path, &vektr::nnue::DEFAULT_NET[..1000]).unwrap();
    let (out, _) = session(
        &format!("setoption name EvalFile value {}\nposition startpos\ngo depth 2\n", path.display()),
        500,
    );
    let _ = std::fs::remove_file(&path);
    assert!(out.lines().any(|l| l.starts_with("info string error")));
    assert!(out.lines().any(|l| l.starts_with("bestmove ") && !l.contains("0000")));
}

// Depth 2 rather than 1: the leaf after two plies has the root's side to move, so the raised
// bias raises the root score; at depth 1 the leaf belongs to the opponent and it would lower it.
#[test]
fn a_loaded_evalfile_changes_the_score() {
    let (base, _) = session("position startpos\ngo depth 2\n", 500);
    let path = raised_net_file("score");
    let (raised, _) = session(
        &format!("setoption name EvalFile value {path}\nposition startpos\ngo depth 2\n"),
        500,
    );
    let _ = std::fs::remove_file(&path);
    let diff = last_cp(&raised) - last_cp(&base);
    assert!((350..=450).contains(&diff), "score moved by {diff}");
}

#[test]
fn the_loaded_network_survives_a_hash_change() {
    let (base, _) = session("position startpos\ngo depth 2\n", 500);
    let path = raised_net_file("hash");
    let (raised, _) = session(
        &format!(
            "setoption name EvalFile value {path}\nsetoption name Hash value 8\nposition startpos\ngo depth 2\n"
        ),
        500,
    );
    let _ = std::fs::remove_file(&path);
    let diff = last_cp(&raised) - last_cp(&base);
    assert!((350..=450).contains(&diff), "score moved by {diff}");
}

#[test]
fn parameters_are_listed_as_options() {
    let (out, _) = session("uci\nquit\n", 0);
    let spec = vektr::params::spec();
    assert!(!spec.is_empty());
    for (name, default, lo, hi) in spec {
        let line = format!("option name {name} type spin default {default} min {lo} max {hi}");
        assert!(out.contains(&line), "missing: {line}");
    }
}

#[test]
fn threads_option_is_advertised_to_64() {
    let (out, _) = session("uci\nquit\n", 0);
    assert!(out.contains("option name Threads type spin default 1 min 1 max 64"));
}

#[test]
fn three_threads_answer_once() {
    let (out, _) =
        session("setoption name Threads value 3\nposition startpos\ngo movetime 300\n", 1000);
    let moves: Vec<&str> = out.lines().filter(|l| l.starts_with("bestmove ")).collect();
    assert_eq!(moves.len(), 1, "{out}");
    let mv = moves[0].split(' ').nth(1).unwrap();
    let mut p = vektr::position::Position::startpos();
    assert!(p.play_uci(mv).is_ok(), "illegal move {mv}");
}

/// One output line, the index of the last script line written before it arrived, and the
/// milliseconds between that write and its arrival.
struct Stamped {
    text: String,
    after_step: usize,
    ms: u64,
}

/// Writes each line, sleeps its milliseconds, then closes the input and waits for the engine
/// to exit (killing it after three seconds).
fn staged(steps: &[(&str, u64)]) -> Vec<Stamped> {
    use std::sync::{Arc, Mutex};
    let mut child = Command::new(env!("CARGO_BIN_EXE_vektr"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let stdout = child.stdout.take().unwrap();
    let last_write = Arc::new(Mutex::new((0usize, Instant::now())));
    let seen = last_write.clone();
    let reader = std::thread::spawn(move || {
        use std::io::BufRead;
        let mut lines = Vec::new();
        for line in std::io::BufReader::new(stdout).lines() {
            let Ok(text) = line else { break };
            let (after_step, at) = *seen.lock().unwrap();
            lines.push(Stamped { text, after_step, ms: at.elapsed().as_millis() as u64 });
        }
        lines
    });
    for (i, (line, wait_ms)) in steps.iter().enumerate() {
        *last_write.lock().unwrap() = (i, Instant::now());
        let _ = writeln!(stdin, "{line}");
        let _ = stdin.flush();
        std::thread::sleep(Duration::from_millis(*wait_ms));
    }
    drop(stdin);
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        if child.try_wait().unwrap().is_some() {
            break;
        }
        if Instant::now() > deadline {
            child.kill().unwrap();
            panic!("engine did not exit within 3 seconds of its input closing");
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    reader.join().unwrap()
}

fn bestmoves(out: &[Stamped]) -> Vec<&Stamped> {
    out.iter().filter(|l| l.text.starts_with("bestmove ")).collect()
}

#[test]
fn ponder_option_is_advertised() {
    let (out, _) = session("uci\nquit\n", 0);
    assert!(out.contains("option name Ponder type check default false"));
}

#[test]
fn bestmove_names_a_ponder_move() {
    let (out, _) = session("position startpos\ngo depth 6\n", 1500);
    let bm = out.lines().find(|l| l.starts_with("bestmove ")).unwrap();
    let parts: Vec<&str> = bm.split(' ').collect();
    assert!(parts.len() == 4 && parts[2] == "ponder", "{bm}");
}

#[test]
fn ponder_ignores_the_clock_until_ponderhit() {
    let out = staged(&[
        ("position startpos moves e2e4", 0),
        ("go ponder wtime 1000 btime 1000", 1500),
        ("ponderhit", 1000),
    ]);
    let bms = bestmoves(&out);
    assert_eq!(bms.len(), 1, "{:?}", out.iter().map(|l| &l.text).collect::<Vec<_>>());
    assert_eq!(bms[0].after_step, 2, "bestmove came before ponderhit");
}

#[test]
fn ponderhit_limits_count_from_the_hit() {
    // With the default parameters and Move Overhead 100, `wtime 10000` gives
    // usable = 9900, target = min(9900 / 26, 9900 / 3) = 380, soft = 53% = 201 ms and
    // hard = 223% = 847 ms, all counted from the hit. After 2000 ms of pondering, counting
    // from the search start would end the search at once (under ~100 ms); counting from the hit
    // it runs to about the soft limit. The bounds sit well inside both figures.
    let out = staged(&[
        ("position startpos", 0),
        ("go ponder wtime 10000 btime 10000 winc 0 binc 0", 2000),
        ("ponderhit", 1800),
    ]);
    let bms = bestmoves(&out);
    assert_eq!(bms.len(), 1);
    assert_eq!(bms[0].after_step, 2);
    assert!(bms[0].ms >= 100, "answered {} ms after ponderhit: counted from the search start", bms[0].ms);
    assert!(bms[0].ms < 1500, "took {} ms after ponderhit", bms[0].ms);
}

#[test]
fn ponderhit_after_finished_ponder_search_answers_at_once() {
    let out = staged(&[("position startpos", 0), ("go ponder depth 2", 500), ("ponderhit", 400)]);
    let bms = bestmoves(&out);
    assert_eq!(bms.len(), 1);
    assert_eq!(bms[0].after_step, 2, "bestmove printed while still pondering");
    assert!(bms[0].ms < 200, "took {} ms", bms[0].ms);
}

#[test]
fn ponder_stop_prints_one_bestmove() {
    let out = staged(&[
        ("position startpos", 0),
        ("go ponder wtime 60000 btime 60000", 300),
        ("stop", 300),
    ]);
    assert_eq!(bestmoves(&out).len(), 1);
}

#[test]
fn quit_during_a_ponder_search_exits() {
    let out =
        staged(&[("position startpos", 0), ("go ponder wtime 60000 btime 60000", 200), ("quit", 0)]);
    assert!(bestmoves(&out).len() <= 1);
}

#[test]
fn ponder_miss_then_new_go() {
    let out = staged(&[
        ("position startpos moves e2e4", 0),
        ("go ponder wtime 60000 btime 60000", 300),
        ("stop", 0),
        ("position startpos moves d2d4", 0),
        ("go movetime 200", 600),
    ]);
    let bms = bestmoves(&out);
    assert_eq!(bms.len(), 2);
    let mv = bms[1].text.split(' ').nth(1).unwrap();
    let mut p = vektr::position::Position::startpos();
    p.play_uci("d2d4").unwrap();
    assert!(p.play_uci(mv).is_ok(), "illegal move {mv}");
}

#[test]
fn ponder_miss_then_new_go_with_three_threads() {
    let out = staged(&[
        ("setoption name Threads value 3", 0),
        ("position startpos moves e2e4", 0),
        ("go ponder wtime 60000 btime 60000", 300),
        ("stop", 0),
        ("position startpos moves d2d4", 0),
        ("go movetime 200", 600),
    ]);
    let bms = bestmoves(&out);
    assert_eq!(bms.len(), 2);
    let mv = bms[1].text.split(' ').nth(1).unwrap();
    let mut p = vektr::position::Position::startpos();
    p.play_uci("d2d4").unwrap();
    assert!(p.play_uci(mv).is_ok(), "illegal move {mv}");
}

#[test]
fn ponderhit_with_three_threads_prints_one_bestmove_after_the_hit() {
    let out = staged(&[
        ("setoption name Threads value 3", 0),
        ("position startpos moves e2e4", 0),
        ("go ponder wtime 60000 btime 60000", 300),
        ("ponderhit", 1500),
    ]);
    let bms = bestmoves(&out);
    assert_eq!(bms.len(), 1);
    assert_eq!(bms[0].after_step, 3, "bestmove printed before ponderhit");
}

#[test]
fn the_name_shows_the_release_written_beside_the_binary() {
    // A champion's build as `vektr-ops sync` leaves it: the binary and its release, reached
    // through a symlink as the bot reaches it through `builds/current`.
    let dir = std::env::temp_dir().join(format!("vektr-release-{}", std::process::id()));
    let build = dir.join("abc");
    std::fs::create_dir_all(&build).unwrap();
    std::fs::copy(env!("CARGO_BIN_EXE_vektr"), build.join("vektr")).unwrap();
    std::fs::write(build.join("release"), "0.7.0\n").unwrap();
    let _ = std::fs::remove_file(dir.join("current"));
    std::os::unix::fs::symlink("abc", dir.join("current")).unwrap();
    let mut child = Command::new(dir.join("current").join("vektr"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    child.stdin.take().unwrap().write_all(b"uci\nquit\n").unwrap();
    let out = child.wait_with_output().unwrap();
    std::fs::remove_dir_all(&dir).unwrap();
    let out = String::from_utf8(out.stdout).unwrap();
    let first = out.lines().next().unwrap();
    assert!(first.starts_with("id name Vektr64 0.7.0 ("), "{first}");
}

#[test]
fn without_a_release_the_name_shows_the_crate_version_and_commit() {
    let (out, _) = session("uci\nquit\n", 0);
    let first = out.lines().next().unwrap();
    let prefix = format!("id name Vektr64 {} (", env!("CARGO_PKG_VERSION"));
    assert!(first.starts_with(&prefix) && first.ends_with(')'), "{first}");
}

#[test]
fn wide_evalfiles_load_and_scale_through_uci() {
    use vektr::nnue::{HIDDEN, INPUTS};
    for qb in [512i32, 1024] {
        let mut bytes = b"VKNN".to_vec();
        bytes.extend(2u32.to_le_bytes());
        bytes.extend((HIDDEN as u32).to_le_bytes());
        bytes.extend(qb.to_le_bytes());
        bytes.resize(16 + (INPUTS + 3) * HIDDEN * 2, 0);
        bytes.extend((255 * qb).to_le_bytes());
        let path = std::env::temp_dir().join(format!("vektr-wide-{}-{qb}.vknn", std::process::id()));
        std::fs::write(&path, bytes).unwrap();
        let (out, status) = session(
            &format!("setoption name EvalFile value {}\nposition startpos\ngo depth 2\n", path.display()),
            500,
        );
        std::fs::remove_file(path).unwrap();
        assert!(status.success() && !out.contains("info string error"), "{out}");
        assert_eq!(last_cp(&out), 400, "{out}");
    }
}
