use std::io::Write;
use std::process::{Command, Output, Stdio};
use vektr::{nnue::Network, position::Position};

fn diagnose(input: &str) -> Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_vektr"))
        .arg("diagnose")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    child.stdin.take().unwrap().write_all(input.as_bytes()).unwrap();
    child.wait_with_output().unwrap()
}

#[test]
fn matches_nnue_and_resets_between_positions() {
    let start = Position::startpos();
    let fen = start.board.to_string();
    let capture = "4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1";
    let result = diagnose(&format!("{fen}\n{capture}\n{fen}\n"));
    assert!(result.status.success());
    let output = String::from_utf8(result.stdout).unwrap();
    let scores: Vec<_> = output.lines().collect();
    let expected = Network::embedded().evaluate_board(&start.board);
    assert_eq!(scores.len(), 3);
    assert_eq!(scores[0], format!("{expected} {expected}"));
    assert_eq!(scores[0], scores[2]);
    let pair: Vec<i32> = scores[1].split_whitespace().map(|s| s.parse().unwrap()).collect();
    assert!(pair[1] > pair[0]);
}

#[test]
fn refuses_invalid_fen() {
    assert!(!diagnose("invalid\n").status.success());
}

#[test]
fn trace_replays_to_the_exact_stand_pat_score_and_resets() {
    use vektr::search::Searcher;
    let net = Network::embedded();
    let mut trace = Searcher::endpoint_probe(net.clone());
    let mut saw_capture = false;
    for fen in [
        "4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1",
        "2bqr1k1/r7/2p3pp/1p1p2bN/p1nP4/P3P1NP/1PQ2PP1/2R2RK1 w - - 0 21",
        "r1bqr1k1/pp3p1p/6p1/b3P1N1/8/P1P5/2QBP1PP/R3KB1R b KQ - 0 14",
        "4k3/8/8/8/8/8/8/4K3 b - - 0 1",
    ] {
        let mut pos = Position::from_fen(fen).unwrap();
        let start = pos.board.clone();
        let (raw, quiet, line) = trace(&mut pos);
        assert_eq!(pos.board, start);
        assert_eq!((raw, quiet), Searcher::diagnostic_scores(net.clone(), &mut pos));
        saw_capture |= !line.is_empty();
        for mv in line {
            assert!(pos.board.is_legal(mv));
            pos.play(mv);
        }
        let sign = if start.side_to_move() == pos.board.side_to_move() { 1 } else { -1 };
        assert_eq!(quiet, sign * net.evaluate_board(&pos.board));
    }
    assert!(saw_capture);
}
