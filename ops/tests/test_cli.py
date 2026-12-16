import json
from pathlib import Path

from typer.testing import CliRunner

from vektr_ops.cli import app


def test_play_without_token_fails_clearly(monkeypatch, tmp_path):
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    r = CliRunner().invoke(app, ["play", "--dry-run"])
    assert r.exit_code == 2 and "LICHESS_TOKEN is not set" in r.output


def test_dry_run_prints_config_without_token(monkeypatch):
    monkeypatch.setenv("LICHESS_TOKEN", "lip_secret_value")
    monkeypatch.setattr("vektr_ops.cli.build_engine", lambda root: None)
    r = CliRunner().invoke(app, ["play", "--dry-run"])
    assert r.exit_code == 0 and "Hash" in r.output and "lip_secret_value" not in r.output


def test_bootstrap_promote_then_rollback_explains(monkeypatch, tmp_path):
    from vektr_ops.manifest import load
    from vektr_ops.store import LocalStore

    monkeypatch.setenv("VEKTR_STORE", str(tmp_path))
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "a" * 40)
    r = CliRunner().invoke(app, ["promote", "main", "--bootstrap"])
    assert r.exit_code == 0 and "champion: aaaaaaaaaaaa" in r.output
    assert load(LocalStore(tmp_path)).champion == "a" * 12
    r = CliRunner().invoke(app, ["rollback"])
    assert r.exit_code == 2 and "no previous champion" in r.output


def test_promote_without_a_passed_gate_is_refused(monkeypatch, tmp_path):
    from helpers import B, store_with_champion_and_candidate

    store_with_champion_and_candidate(tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    r = CliRunner().invoke(app, ["promote", B[:12]])
    assert r.exit_code == 2 and "has not passed the gate" in r.output


def test_gate_refuses_a_commit_that_is_not_pushed(monkeypatch, tmp_path):
    from helpers import store_with_champion_only

    store_with_champion_only(tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "b" * 40)
    monkeypatch.setattr("vektr_ops.cli.is_pushed", lambda root, commit: False)
    r = CliRunner().invoke(app, ["gate", "HEAD"])
    assert r.exit_code == 2 and "push it first" in r.output


def test_gate_without_a_champion_explains(monkeypatch, tmp_path):
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path))
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "b" * 40)
    monkeypatch.setattr("vektr_ops.cli.is_pushed", lambda root, commit: True)
    r = CliRunner().invoke(app, ["gate", "HEAD"])
    assert r.exit_code == 2 and "promote" in r.output and "--bootstrap" in r.output


def test_store_commands_explain_a_missing_store(monkeypatch, tmp_path):
    monkeypatch.delenv("VEKTR_STORE", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    r = CliRunner().invoke(app, ["rollback"])
    assert r.exit_code == 2 and "HF_TOKEN or VEKTR_STORE" in r.output


def test_play_uses_the_followed_champion_when_there_is_one(monkeypatch, tmp_path):
    import shutil

    from vektr_ops.cli import repo_root

    real = repo_root()
    (tmp_path / "bot").mkdir()
    shutil.copy(real / "bot" / "config.template.yml", tmp_path / "bot" / "config.template.yml")
    build = tmp_path / "builds" / "abc"
    build.mkdir(parents=True)
    (build / "vektr").write_bytes(b"x")
    (tmp_path / "builds" / "current").symlink_to("abc")
    monkeypatch.setenv("LICHESS_TOKEN", "lip_secret_value")
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.cli.build_engine", lambda root: 1 / 0)  # must not rebuild
    r = CliRunner().invoke(app, ["play", "--dry-run"])
    assert r.exit_code == 0 and str(tmp_path / "builds" / "current") in r.output


def test_sync_command_reports_a_refusal(monkeypatch, tmp_path):
    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 1 and "no champion" in r.output
    assert (tmp_path / "state" / "sync-error").exists()


def offline(monkeypatch):
    def down(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr("vektr_ops.cli.urllib.request.urlopen", down)
    monkeypatch.setattr("vektr_ops.page.urllib.request.urlopen", down)


def test_status_without_a_store_still_works(monkeypatch, tmp_path):
    offline(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    r = CliRunner().invoke(app, ["status"])
    assert r.exit_code == 0 and "store: not configured" in r.output
    assert "lichess: unreachable" in r.output


def test_status_shows_champion_gate_and_sync_error(monkeypatch, tmp_path):
    from helpers import B, store_with_champion_and_candidate

    from vektr_ops.manifest import load, reject, save

    offline(monkeypatch)
    s, m = store_with_champion_and_candidate(tmp_path)
    m.champion_version().anchor = {"elo": 1950.0, "margin": 30.0, "games": 800}
    reject(m, B[:12], {"decision": "reject", "games": 5200, "elo": -1.2, "margin": 6.0})
    save(s, m)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "sync-error").write_text("SyncRefused: boom")
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert "champion: aaaaaaaaaaaa" in out and "playing: working-tree build" in out
    assert "anchor rating: 1950 ±30" in out
    assert "last gate: bbbbbbbbbbbb reject" in out and "sync error: SyncRefused: boom" in out


def test_status_shows_each_open_gate_s_progress(monkeypatch, tmp_path):
    from helpers import store_with_champion_and_candidate

    offline(monkeypatch)
    store_with_champion_and_candidate(tmp_path)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.pooled", lambda store, test: ((15, 58, 86, 105, 36), 600))
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert "open tests: 1" in out
    assert "gate: bbbbbbbbbbbb 600 games, +51.9 ±21.4 Elo, LLR +2.15 (accept at +2.94, reject at -2.94)" in out


def test_status_shows_a_gate_with_no_games_yet(monkeypatch, tmp_path):
    from helpers import store_with_champion_and_candidate

    offline(monkeypatch)
    store_with_champion_and_candidate(tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert "gate: bbbbbbbbbbbb 0 games, LLR +0.00 (accept at +2.94, reject at -2.94)" in out


def test_status_survives_a_gate_that_cannot_be_read(monkeypatch, tmp_path):
    from helpers import store_with_champion_and_candidate

    def broken(store, test):
        raise ValueError("bad batch")

    offline(monkeypatch)
    store_with_champion_and_candidate(tmp_path)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.pooled", broken)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    r = CliRunner().invoke(app, ["status"])
    assert r.exit_code == 0 and "gate: bbbbbbbbbbbb unavailable (ValueError)" in r.output
    assert "self-play:" in r.output


def test_status_shows_selfplay_progress(monkeypatch, tmp_path):
    from helpers import store_with_champion_only

    offline(monkeypatch)
    s, _ = store_with_champion_only(tmp_path)
    for i in range(2):
        s.write_bytes("data", f"selfplay/20261128T00000{i}Z-none-box-0000.vkd.gz", b"x")
    s.write_bytes("data", "experience/game.fens", b"fen\n")
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert "self-play: 2 of 120 shards for network none, lost games: 1" in out


def test_page_command_writes_the_file(monkeypatch, tmp_path):
    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    r = CliRunner().invoke(app, ["page", "--out", str(tmp_path / "site")])
    assert r.exit_code == 0
    assert "<title>Vektr64 status</title>" in (tmp_path / "site" / "index.html").read_text()


def test_reject_command_withdraws_a_candidate(monkeypatch, tmp_path):
    from helpers import B, store_with_champion_and_candidate

    from vektr_ops.manifest import load

    s, _ = store_with_champion_and_candidate(tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    r = CliRunner().invoke(app, ["reject", B[:12]])
    after = load(s).get(B[:12])
    assert r.exit_code == 0 and "rejected" in r.output
    assert after.status == "rejected" and after.gate["reason"] == "withdrawn"
    r = CliRunner().invoke(app, ["reject", "nosuchid"])
    assert r.exit_code == 2 and "no version" in r.output


def test_gate_on_a_withdrawn_version_says_so(monkeypatch, tmp_path):
    from helpers import B, store_with_champion_and_candidate

    store_with_champion_and_candidate(tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: B)
    monkeypatch.setattr("vektr_ops.cli.is_pushed", lambda root, commit: True)
    CliRunner().invoke(app, ["reject", B[:12]])
    r = CliRunner().invoke(app, ["gate", "some-ref"])
    assert r.exit_code == 0 and "already rejected (withdrawn)" in r.output


def cli_setup(monkeypatch, tmp_path):
    from vektr_ops.store import LocalStore

    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    nets = tmp_path / "engine" / "nets"
    nets.mkdir(parents=True)
    (nets / "default.vknn").write_bytes(b"old net")
    (nets / "default.check").write_bytes(b"old check")
    store = LocalStore(tmp_path / "store")
    store.write_bytes("nets", "runs/r1/net.vknn", b"network")
    store.write_bytes("nets", "runs/r1/net.check", b"check")
    return nets


def test_install_net_of_an_unknown_run_exits_2(monkeypatch, tmp_path):
    cli_setup(monkeypatch, tmp_path)
    r = CliRunner().invoke(app, ["install-net", "nope"])
    assert r.exit_code == 2 and "no network" in r.output


def test_install_net_with_a_failing_netcheck_exits_1_and_leaves_the_engine_alone(monkeypatch, tmp_path):
    nets = cli_setup(monkeypatch, tmp_path)
    monkeypatch.setattr("vektr_ops.cli.engine_check", lambda root: ["mismatch: score 12 != 13"])
    r = CliRunner().invoke(app, ["install-net", "r1"])
    assert r.exit_code == 1 and "mismatch: score 12 != 13" in r.output
    assert (nets / "default.vknn").read_bytes() == b"old net"
    assert (nets / "default.check").read_bytes() == b"old check"


def test_install_net_installs_when_the_check_passes(monkeypatch, tmp_path):
    nets = cli_setup(monkeypatch, tmp_path)
    monkeypatch.setattr("vektr_ops.cli.engine_check", lambda root: [])
    r = CliRunner().invoke(app, ["install-net", "r1"])
    assert r.exit_code == 0 and (nets / "default.vknn").read_bytes() == b"network"


def test_train_reports_a_failed_run_and_exits_1(monkeypatch, tmp_path):
    cli_setup(monkeypatch, tmp_path)

    def boom(*a, **k):
        raise RuntimeError("trainer exited with status 1")

    monkeypatch.setattr("vektr_ops.training.run_training", boom)
    r = CliRunner().invoke(app, ["train", "--run", "r1", "--minutes", "1"])
    assert r.exit_code == 1 and "trainer exited with status 1" in r.output


from vektr_ops.selfplay import PER_NET


def test_train_passes_selfplay(monkeypatch, tmp_path):
    cli_setup(monkeypatch, tmp_path)
    seen = {}

    def fake(*a, **k):
        seen.update(k)
        return {"net": "n", "val_loss": 1.0}

    monkeypatch.setattr("vektr_ops.training.run_training", fake)
    r = CliRunner().invoke(app, ["train", "--run", "r1", "--minutes", "1", "--selfplay", "7"])
    assert r.exit_code == 0 and seen["selfplay"] == 7
    CliRunner().invoke(app, ["train", "--run", "r1", "--minutes", "1"])
    assert seen["selfplay"] == PER_NET


def gate_setup(monkeypatch, tmp_path, net, passes):
    from helpers import store_with_champion_only

    store_with_champion_only(tmp_path)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "b" * 40)
    monkeypatch.setattr("vektr_ops.cli.is_pushed", lambda root, commit: True)
    monkeypatch.setattr("vektr_ops.builds.net_hash", lambda root, commit: net)
    monkeypatch.setattr("vektr_ops.builds.ensure_build", lambda root, commit: tmp_path / "vektr")
    monkeypatch.setattr("vektr_ops.builds.netcheck", lambda binary: passes)
    monkeypatch.setattr("vektr_ops.gate.step", lambda *a, **k: {"decision": "continue", "games": 0, "llr": 0.0, "elo": 0.0, "margin": 0.0})


def test_gate_refuses_a_candidate_that_fails_netcheck(monkeypatch, tmp_path):
    from vektr_ops.manifest import load
    from vektr_ops.store import LocalStore

    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", False)
    r = CliRunner().invoke(app, ["gate", "HEAD"])
    assert r.exit_code == 2 and "engine and trainer disagree on the network" in r.output
    assert [v.id for v in load(LocalStore(tmp_path / "store")).versions] == ["a" * 12]


def test_gate_registers_the_network_hash(monkeypatch, tmp_path):
    from vektr_ops.manifest import load
    from vektr_ops.store import LocalStore

    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    r = CliRunner().invoke(app, ["gate", "HEAD", "--max-batches", "1"])
    assert r.exit_code == 0, r.output
    assert load(LocalStore(tmp_path / "store")).get("b" * 12).net == "0123456789abcdef"


def test_sync_reports_lost_games(monkeypatch, tmp_path):
    import os

    from test_experience import LOSS
    from vektr_ops import sync as sync_mod

    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr(sync_mod, "sync", lambda *a, **k: "unchanged")
    records = tmp_path / "bot" / "game_records"
    records.mkdir(parents=True)
    game = records / "x vs Vektr64 - abc.pgn"
    game.write_text(LOSS)
    os.utime(game, (1, 1))
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 0 and "lost games added: 1" in r.output


def test_an_unavailable_store_for_lost_games_does_not_fail_the_sync(monkeypatch, tmp_path):
    from vektr_ops import experience, sync as sync_mod
    from vektr_ops.store import StoreUnavailable

    def down(*a, **k):
        raise StoreUnavailable("hub down")

    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr(sync_mod, "sync", lambda *a, **k: "unchanged")
    monkeypatch.setattr(experience, "upload_experience", down)
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 0 and "lost games not added: StoreUnavailable: hub down" in r.output


def test_a_vanishing_record_does_not_fail_the_sync(monkeypatch, tmp_path):
    from vektr_ops import experience, sync as sync_mod

    def gone(*a, **k):
        raise OSError("record vanished")

    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr(sync_mod, "sync", lambda *a, **k: "unchanged")
    monkeypatch.setattr(experience, "upload_experience", gone)
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 0 and "lost games not added: OSError: record vanished" in r.output


def test_the_page_is_refreshed_even_when_the_game_upload_fails_badly(monkeypatch, tmp_path):
    from vektr_ops import sync as sync_mod

    def boom(*a, **k):
        raise RuntimeError("boom")

    refreshed = []
    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.cli.refresh_page", lambda root: refreshed.append(root))
    monkeypatch.setattr(sync_mod, "sync", lambda *a, **k: "unchanged")
    monkeypatch.setattr(sync_mod, "upload_games", boom)
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code != 0 and refreshed == [tmp_path]


def test_datagen_refuses_when_this_machine_must_not_play(monkeypatch, tmp_path):
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path))
    monkeypatch.setattr("vektr_ops.match.bot_here", lambda: True)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.machine", lambda: (2, 4000))
    r = CliRunner().invoke(app, ["datagen"])
    assert r.exit_code == 1 and "must not play" in r.output


def test_a_broken_experience_import_does_not_fail_the_sync(monkeypatch, tmp_path):
    import sys

    from vektr_ops import sync as sync_mod

    offline(monkeypatch)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr(sync_mod, "sync", lambda *a, **k: "unchanged")
    import vektr_ops

    monkeypatch.delattr(vektr_ops, "experience", raising=False)
    monkeypatch.setitem(sys.modules, "vektr_ops.experience", None)
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 0 and "lost games not added:" in r.output


# --- vektr-ops round, and spend and rounds in status ---

import pytest

ROUND_ENV = {"RUNPOD_API_KEY": "rk_SECRET", "HF_TOKEN": "hf_SECRET", "VEKTR_AUTO_ROUNDS": "1", "VEKTR_MONTHLY_CAP_USD": "10"}


@pytest.fixture
def cli(monkeypatch, tmp_path):
    """Invoke the app with the repo root and the store inside tmp_path and a clean environment."""
    for name in ("RUNPOD_API_KEY", "HF_TOKEN", "HF_BURST_TOKEN", "VEKTR_AUTO_ROUNDS", "VEKTR_MONTHLY_CAP_USD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.cli.utc_now", lambda: "2026-12-01T04:00:00Z")
    monkeypatch.setattr("vektr_ops.cli.urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    return lambda *args: CliRunner().invoke(app, list(args))


def snapshot(path):
    return sorted((str(p.relative_to(path)), p.read_bytes()) for p in path.rglob("*") if p.is_file())


def test_round_dry_run_says_why_not_and_writes_nothing(cli, store, tmp_path):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    before = snapshot(tmp_path / "store")
    r = cli("round", "--dry-run")
    assert r.exit_code == 0 and r.output.strip() == "no round: automatic rounds are off"
    assert snapshot(tmp_path / "store") == before


def test_round_dry_run_would_start_and_names_missing_keys(cli, monkeypatch, tmp_path):
    from helpers import A, store_with_champion
    from vektr_ops import manifest
    from test_rounds import add_shards, NET

    s = store_with_champion(tmp_path / "store", A)
    manifest.update(s, lambda m: setattr(m.get(A[:12]), "net", NET))
    add_shards(s, 120)
    monkeypatch.setattr("vektr_ops.builds.version_hidden", lambda store, root, version: 128)
    monkeypatch.setenv("VEKTR_AUTO_ROUNDS", "1")
    monkeypatch.setenv("VEKTR_MONTHLY_CAP_USD", "10")
    assert cli("round", "--dry-run").output.strip() == "no round: RUNPOD_API_KEY is not set"
    monkeypatch.setenv("RUNPOD_API_KEY", "rk_SECRET")
    assert cli("round", "--dry-run").output.strip() == "no round: HF_TOKEN is not set"
    monkeypatch.setenv("HF_TOKEN", "hf_SECRET")
    before = snapshot(tmp_path / "store")
    r = cli("round", "--dry-run")
    assert r.exit_code == 0 and r.output.strip() == "would start a round"
    assert snapshot(tmp_path / "store") == before


def test_round_dry_run_reports_an_open_round(cli, tmp_path):
    from helpers import store_with_champion
    from test_rounds import put_round

    s = store_with_champion(tmp_path / "store")
    put_round(s, status="gating")
    assert cli("round", "--dry-run").output.strip() == "round auto-20261129-1: gating"


def test_round_is_off_without_the_flag(cli, monkeypatch, tmp_path):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    monkeypatch.setenv("VEKTR_MONTHLY_CAP_USD", "10")
    r = cli("round")
    assert r.exit_code == 0 and r.output.strip() == "no round: automatic rounds are off"


@pytest.mark.parametrize("cap", ["", "abc", "0", "-1", "nan"])
def test_round_is_off_with_a_bad_cap(cli, monkeypatch, tmp_path, cap):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    monkeypatch.setenv("VEKTR_AUTO_ROUNDS", "1")
    monkeypatch.setenv("VEKTR_MONTHLY_CAP_USD", cap)
    r = cli("round")
    assert r.exit_code == 0 and r.output.strip() == "no round: no monthly cap is set"


def test_round_prints_the_step_line(cli, monkeypatch, tmp_path):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    seen = {}

    def fake(store, root, env, now, **kw):
        seen.update(root=root, env=env, now=now)
        return "round x: started, training (attempt 1)"

    monkeypatch.setattr("vektr_ops.rounds.step", fake)
    monkeypatch.setenv("VEKTR_AUTO_ROUNDS", "1")
    r = cli("round")
    assert r.exit_code == 0 and r.output.strip() == "round x: started, training (attempt 1)"
    assert seen["root"] == tmp_path and seen["now"] == "2026-12-01T04:00:00Z"
    assert seen["env"]["VEKTR_AUTO_ROUNDS"] == "1"


def test_round_failure_exits_one_and_hides_secrets(cli, monkeypatch, tmp_path):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")

    def boom(*a, **k):
        raise RuntimeError("bad key rk_SECRET here")

    monkeypatch.setattr("vektr_ops.rounds.step", boom)
    monkeypatch.setenv("RUNPOD_API_KEY", "rk_SECRET")
    r = cli("round")
    assert r.exit_code == 1 and "round failed: RuntimeError: bad key *** here" in r.output
    assert "rk_SECRET" not in r.output


def test_round_exits_zero_when_another_step_holds_the_lock(cli, tmp_path):
    import fcntl

    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    (tmp_path / "state").mkdir()
    with open(tmp_path / "state" / "round.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        r = cli("round")
        assert r.exit_code == 0 and r.output.strip() == "another round step is running"
        # a dry run takes no lock: it reads the state even while a step holds it
        assert cli("round", "--dry-run").output.strip() == "no round: automatic rounds are off"
    assert cli("round", "--dry-run").output.strip() == "no round: automatic rounds are off"


def test_round_dry_run_reports_an_open_round_while_a_step_holds_the_lock(cli, tmp_path):
    import fcntl

    from helpers import store_with_champion
    from test_rounds import put_round

    s = store_with_champion(tmp_path / "store")
    put_round(s, status="training")
    (tmp_path / "state").mkdir()
    with open(tmp_path / "state" / "round.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        r = cli("round", "--dry-run")
    assert r.exit_code == 0 and r.output.strip() == "round auto-20261129-1: training"


def test_status_shows_spend_round_and_switch(cli, monkeypatch, tmp_path):
    from helpers import store_with_champion
    from test_rounds import put_round
    from vektr_ops import spend

    s = store_with_champion(tmp_path / "store")
    entry = spend.open_entry(s, "r1", "2026-12-01T01:00:00Z", 0.65)
    spend.close_entry(s, entry, pod="p", gpu="g", rate=0.42, seconds=1800, ended="2026-12-01T01:30:00Z")
    out = cli("status").output
    assert "spend this month: $0.21 (no cap set)" in out
    assert "round: none yet" in out and "automatic rounds: off" in out
    put_round(s, status="gating")
    monkeypatch.setenv("VEKTR_AUTO_ROUNDS", "1")
    monkeypatch.setenv("VEKTR_MONTHLY_CAP_USD", "5")
    out = cli("status").output
    assert "spend this month: $0.21 of $5.00" in out
    assert "round: auto-20261129-1 gating" in out and "automatic rounds: on" in out


@pytest.mark.parametrize("cap", ["", "abc", "0", "-1", "nan"])
def test_status_says_off_when_the_flag_is_on_without_a_cap(cli, monkeypatch, tmp_path, cap):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    monkeypatch.setenv("VEKTR_AUTO_ROUNDS", "1")
    monkeypatch.setenv("VEKTR_MONTHLY_CAP_USD", cap)
    out = cli("status").output
    assert "automatic rounds: off (no monthly cap is set)" in out and "automatic rounds: on" not in out


def test_status_says_on_with_a_valid_cap(cli, monkeypatch, tmp_path):
    from helpers import store_with_champion

    store_with_champion(tmp_path / "store")
    monkeypatch.setenv("VEKTR_AUTO_ROUNDS", "1")
    monkeypatch.setenv("VEKTR_MONTHLY_CAP_USD", "5")
    assert "automatic rounds: on" in cli("status").output


def test_round_reports_a_fault_before_the_lock_as_round_failed(cli, monkeypatch):
    def boom(root):
        raise OSError("cannot read .env")

    monkeypatch.setattr("vektr_ops.cli.load_env", boom)
    r = cli("round")
    assert r.exit_code == 1 and "round failed: OSError: cannot read .env" in r.output


def test_round_keeps_the_store_message_and_exit_code(cli, monkeypatch):
    monkeypatch.delenv("VEKTR_STORE")
    r = cli("round")
    assert r.exit_code == 2 and "set HF_TOKEN or VEKTR_STORE" in r.output and "round failed" not in r.output


def test_status_survives_a_broken_round_file(cli, tmp_path):
    from helpers import store_with_champion

    s = store_with_champion(tmp_path / "store")
    s.write_bytes("nets", "rounds/broken.json", b"{not json")
    r = cli("status")
    assert r.exit_code == 0 and "rounds: unavailable (" in r.output and "champion: aaaaaaaaaaaa" in r.output


NET = "0123456789abcdef"


def paired_setup(monkeypatch, tmp_path, *, champion_store, changes, own_net="fedcba9876543210", passes=True, builds_ok=True):
    """A store whose champion has a (store or committed) network, with the build steps faked."""
    from helpers import A

    from vektr_ops import builds
    from vektr_ops.manifest import Manifest, add_candidate, promote, save
    from vektr_ops.store import LocalStore

    s = LocalStore(tmp_path / "store")
    m = Manifest(None, [])
    add_candidate(m, A, "2026-11-27T00:00:00Z", NET if champion_store else None, "store" if champion_store else None)
    promote(m, m.versions[0].id, bootstrap=True)
    save(s, m)
    built = []
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "b" * 40)
    monkeypatch.setattr("vektr_ops.cli.is_pushed", lambda root, commit: True)
    monkeypatch.setattr("vektr_ops.builds.net_hash", lambda root, commit: own_net)
    monkeypatch.setattr("vektr_ops.builds.changes_net", lambda root, commit: changes)

    def build_version(store, root, version):
        built.append(("store", version.id))
        if not builds_ok:
            raise builds.BuildFailed("boom")
        return tmp_path / "vektr"

    def ensure_build(root, commit):
        built.append(("commit", commit[:12]))
        return tmp_path / "vektr"

    monkeypatch.setattr("vektr_ops.builds.build_version", build_version)
    monkeypatch.setattr("vektr_ops.builds.ensure_build", ensure_build)
    monkeypatch.setattr("vektr_ops.builds.netcheck", lambda binary: passes)
    monkeypatch.setattr("vektr_ops.gate.step", lambda *a, **k: {"decision": "continue", "games": 0, "llr": 0.0, "elo": 0.0, "margin": 0.0})
    return s, built


def test_gate_pairs_a_code_only_commit_with_the_champions_store_network(cli, store, monkeypatch, tmp_path):
    from vektr_ops.manifest import load

    _, built = paired_setup(monkeypatch, tmp_path, champion_store=True, changes=False)
    r = cli("gate", "HEAD", "--max-batches", "1")
    assert r.exit_code == 0, r.output
    assert f"testing with the champion's network {NET}" in r.output
    assert built == [("store", "b" * 12 + "-" + NET[:8])]
    v = load(store).get("b" * 12 + "-" + NET[:8])
    assert (v.net, v.net_source, v.engine_commit) == (NET, "store", "b" * 40)


def test_gate_keeps_the_commits_own_network_when_the_commit_changes_it(cli, store, monkeypatch, tmp_path):
    from vektr_ops.manifest import load

    _, built = paired_setup(monkeypatch, tmp_path, champion_store=True, changes=True)
    r = cli("gate", "HEAD", "--max-batches", "1")
    assert r.exit_code == 0, r.output
    assert "champion's network" not in r.output
    assert built == [("commit", "b" * 12)]
    v = load(store).get("b" * 12)
    assert (v.net, v.net_source) == ("fedcba9876543210", None)


def test_gate_is_unchanged_when_the_champions_network_is_committed(cli, store, monkeypatch, tmp_path):
    from vektr_ops.manifest import load

    _, built = paired_setup(monkeypatch, tmp_path, champion_store=False, changes=False)
    monkeypatch.setattr("vektr_ops.builds.changes_net", lambda root, commit: 1 / 0)  # must not be asked
    r = cli("gate", "HEAD", "--max-batches", "1")
    assert r.exit_code == 0, r.output
    assert "champion's network" not in r.output
    assert built == [("commit", "b" * 12)]
    assert load(store).get("b" * 12).net_source is None


def test_a_paired_candidate_that_fails_to_build_or_check_registers_nothing(cli, store, monkeypatch, tmp_path):
    from vektr_ops.manifest import load

    paired_setup(monkeypatch, tmp_path, champion_store=True, changes=False, builds_ok=False)
    r = cli("gate", "HEAD")
    assert r.exit_code == 2 and "does not build" in r.output
    assert [v.id for v in load(store).versions] == ["a" * 12 + "-" + NET[:8]]
    paired_setup(monkeypatch, tmp_path, champion_store=True, changes=False, passes=False)
    r = cli("gate", "HEAD")
    assert r.exit_code == 2 and "engine and trainer disagree on the network" in r.output
    assert [v.id for v in load(store).versions] == ["a" * 12 + "-" + NET[:8]]


def test_status_shows_a_failed_round_s_reason(cli, tmp_path):
    from helpers import store_with_champion
    from test_rounds import put_round

    s = store_with_champion(tmp_path / "store")
    put_round(s, status="failed", reason="no network after 2 attempts")
    assert "round: auto-20261129-1 failed (no network after 2 attempts)" in cli("status").output
    put_round(s, status="failed", reason="y" * 300)
    assert "round: auto-20261129-1 failed (" + "y" * 120 + ")" in cli("status").output
    assert "y" * 121 not in cli("status").output
    put_round(s, status="rejected", reason="ignored")
    assert "round: auto-20261129-1 rejected\n" in cli("status").output


def test_status_selfplay_line_counts_only_shards_after_the_last_round(cli, tmp_path):
    from test_rounds import NET, add_shards, champion_store, put_round

    s = champion_store(tmp_path)
    paths = add_shards(s, 125)
    put_round(s, status="rejected", newest_shard=paths[119], net="f" * 16)
    assert f"self-play: 5 of 120 shards for network {NET}" in cli("status").output


def test_the_datagen_lambda_passes_the_shards_a_round_used(cli, monkeypatch, tmp_path):
    from test_rounds import NET, add_shards, champion_store, put_round

    s = champion_store(tmp_path)
    paths = add_shards(s, 120)
    put_round(s, status="rejected", newest_shard=paths[-1], net="f" * 16)
    seen = {}
    monkeypatch.setattr("vektr_ops.cli.selfplay.step", lambda *a, **k: seen.update(k) or False)
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "a" * 40)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.work", lambda store, root, datagen=None: datagen())
    assert cli("gate", "--work").exit_code == 0
    assert seen["after"] == paths[-1]


OPEN_ROUND_REFUSAL = "an automatic round (auto-20261129-1, gating) is open; wait for it to end, or pass --anyway"


def test_gate_refuses_while_an_automatic_round_is_open(cli, monkeypatch, tmp_path):
    from test_rounds import put_round
    from vektr_ops.manifest import load

    s, built = paired_setup(monkeypatch, tmp_path, champion_store=False, changes=False)
    put_round(s, status="gating")
    r = cli("gate", "HEAD", "--max-batches", "1")
    assert r.exit_code == 2
    assert OPEN_ROUND_REFUSAL in r.output
    assert [v.id for v in load(s).versions] == ["a" * 12]
    assert built == []


def test_gate_anyway_adds_the_candidate_and_notes_the_round(cli, monkeypatch, tmp_path):
    from test_rounds import put_round
    from vektr_ops.manifest import load

    s, _ = paired_setup(monkeypatch, tmp_path, champion_store=False, changes=False)
    put_round(s, status="gating")
    r = cli("gate", "HEAD", "--anyway", "--max-batches", "1")
    assert r.exit_code == 0, r.output
    note = "note: automatic round auto-20261129-1 is open; its candidate was built on the champion's engine at that time"
    assert note in r.output
    assert load(s).get("b" * 12) is not None


def test_gate_is_unchanged_when_no_round_is_open(cli, monkeypatch, tmp_path):
    from test_rounds import put_round
    from vektr_ops.manifest import load

    s, _ = paired_setup(monkeypatch, tmp_path, champion_store=False, changes=False)
    put_round(s, status="rejected")
    r = cli("gate", "HEAD", "--max-batches", "1")
    assert r.exit_code == 0, r.output
    assert "automatic round" not in r.output
    assert load(s).get("b" * 12) is not None


def test_gate_work_runs_while_a_round_is_open(cli, monkeypatch, tmp_path):
    from test_rounds import champion_store, put_round

    s = champion_store(tmp_path)
    put_round(s, status="gating")
    ran = []
    monkeypatch.setattr("vektr_ops.cli.gate_mod.work", lambda store, root, datagen=None: ran.append(True))
    r = cli("gate", "--work")
    assert r.exit_code == 0, r.output
    assert ran == [True] and "automatic round" not in r.output


TUNE_FILE = "# search parameters\nlmr_base 75 0 200\nlmr 1 0 1\naspiration 1 0 1\nasp_window 25 5 100  # width\n"


def tune_setup(monkeypatch, tmp_path, batches=None, committed=TUNE_FILE, working=TUNE_FILE):
    """`committed` is what the commit holds (the tuner reads it); `working` the file on disk."""
    from vektr_ops.results import BatchResult

    params = tmp_path / "engine" / "params"
    params.mkdir(parents=True, exist_ok=True)
    (params / "search.txt").write_text(working)
    monkeypatch.setattr("vektr_ops.cli.committed_params", lambda root, commit: committed)
    monkeypatch.setattr("vektr_ops.match.bot_here", lambda: False)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.machine", lambda: (4, 8000))
    monkeypatch.setattr("vektr_ops.cli.resolve_commit", lambda root, ref: "c" * 40)
    monkeypatch.setattr("vektr_ops.builds.ensure_build", lambda root, commit: tmp_path / "vektr")
    monkeypatch.setattr("vektr_ops.builds.bench_nps", lambda binary: 1_000_000)
    monkeypatch.setattr("vektr_ops.tools.ensure", lambda tool, folder: tmp_path / tool.member)
    calls = []

    def run_batch(fastchess, a, b, **kw):
        calls.append((a, b, kw))
        if batches is not None and len(calls) > batches:
            from vektr_ops.match import Interrupted

            raise Interrupted(BatchResult((0, 0, 0, 0, 0), 0, 0, 0, 0, 0), "")
        return BatchResult((0, 0, 1, 0, 1), 4, 8, 4, 8, 0), ""

    monkeypatch.setattr("vektr_ops.match.run_batch", run_batch)
    return calls


def test_tune_refuses_on_the_bots_machine(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    monkeypatch.setattr("vektr_ops.match.bot_here", lambda: True)
    r = cli("tune", "t1")
    assert r.exit_code == 2 and "plays rated games" in r.output


def test_tune_plays_saves_and_prints_a_table(cli, monkeypatch, tmp_path):
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8")
    assert r.exit_code == 0, r.output
    assert len(calls) == 2  # 32 / (2 * 8)
    a, b, kw = calls[0]
    assert a.cmd == b.cmd and a.options["Hash"] == "16" and "lmr_base" in a.options and "lmr" not in a.options
    assert kw["tc"] == "4.00+0.040" and kw["pairs"] == 8 and kw["jobs"] == 3
    saved = json.loads((tmp_path / "state" / "tune" / "t1.json").read_text())
    assert saved["k"] == 2 and saved["games"] == 32
    assert "name" in r.output and "lmr_base" in r.output and "asp_window" in r.output
    assert (tmp_path / "engine" / "params" / "search.txt").read_text() == TUNE_FILE


def test_tune_alternates_which_engine_fastchess_lists_first(cli, monkeypatch, tmp_path):
    """fastchess handicaps the engine it lists first, so odd seeds list `minus` first, as the gate does."""
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "64", "--pairs", "8")
    assert r.exit_code == 0, r.output
    swaps = [kw["swap"] for _, _, kw in calls]
    assert swaps == [kw["seed"] % 2 == 1 for _, _, kw in calls]
    assert True in swaps and False in swaps
    assert all(a.name == "plus" for a, _, _ in calls)


def test_tune_full_tc_plays_at_the_gate_time_control(cli, monkeypatch, tmp_path):
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "16", "--pairs", "8", "--full-tc")
    assert r.exit_code == 0, r.output
    assert calls[0][2]["tc"] == "8.00+0.080"
    assert json.loads((tmp_path / "state" / "tune" / "t1.json").read_text())["full_tc"] is True


def test_tune_refuses_a_changed_full_tc(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path, batches=1)
    assert cli("tune", "t1", "--games", "32", "--pairs", "8").exit_code == 130
    r = cli("tune", "t1", "--games", "32", "--pairs", "8", "--full-tc")
    assert r.exit_code == 2 and "--full-tc" in r.output


def test_tune_resumes_a_run_saved_before_full_tc_existed(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path, batches=1)
    assert cli("tune", "t1", "--games", "32", "--pairs", "8").exit_code == 130
    state_file = tmp_path / "state" / "tune" / "t1.json"
    saved = json.loads(state_file.read_text())
    del saved["full_tc"]
    state_file.write_text(json.dumps(saved))
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8")
    assert r.exit_code == 0, r.output
    assert calls[0][2]["tc"] == "4.00+0.040"


def test_tune_resumes_from_the_saved_state(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path, batches=2)
    r = cli("tune", "t1", "--games", "64", "--pairs", "8")
    assert r.exit_code == 130
    assert json.loads((tmp_path / "state" / "tune" / "t1.json").read_text())["k"] == 2
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "64", "--pairs", "8")
    assert r.exit_code == 0, r.output
    assert "resuming from 2/4" in r.output and len(calls) == 2


def test_tune_refuses_a_changed_games_value(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    assert cli("tune", "t1", "--games", "32", "--pairs", "8").exit_code == 0
    r = cli("tune", "t1", "--games", "48", "--pairs", "8")
    assert r.exit_code == 2 and "--games" in r.output and "32" in r.output and "48" in r.output


def test_tune_write_changes_only_the_value_column(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    assert cli("tune", "t1", "--games", "32", "--pairs", "8").exit_code == 0
    state_file = tmp_path / "state" / "tune" / "t1.json"
    saved = json.loads(state_file.read_text())
    saved["theta"] = {"lmr_base": 99.6, "asp_window": 31.2}
    state_file.write_text(json.dumps(saved))
    r = cli("tune", "t1", "--games", "32", "--pairs", "8", "--write")
    assert r.exit_code == 0, r.output
    assert (tmp_path / "engine" / "params" / "search.txt").read_text() == TUNE_FILE.replace(
        "lmr_base 75", "lmr_base 100"
    ).replace("asp_window 25 5 100", "asp_window 31 5 100")


def test_tune_write_on_an_unfinished_run_says_so(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path, batches=2)
    assert cli("tune", "t1", "--games", "64", "--pairs", "8").exit_code == 130
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "64", "--pairs", "8", "--write")
    assert r.exit_code == 0, r.output
    assert "note: this run is unfinished (2/4 iterations); these are intermediate values" in r.output
    assert r.output.index("note: this run") < r.output.index("name")
    assert calls == []


def test_tune_write_on_a_finished_run_has_no_unfinished_note(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8", "--write")
    assert r.exit_code == 0, r.output
    assert "unfinished" not in r.output
    assert cli("tune", "t1", "--games", "32", "--pairs", "8", "--write").exit_code == 0


def test_tune_reads_its_parameters_from_the_commit_not_the_working_tree(cli, monkeypatch, tmp_path):
    edited = TUNE_FILE.replace("lmr_base 75 0 200", "lmr_base 10 0 50")
    calls = tune_setup(monkeypatch, tmp_path, committed=TUNE_FILE, working=edited)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8")
    assert r.exit_code == 0, r.output
    saved = json.loads((tmp_path / "state" / "tune" / "t1.json").read_text())
    assert saved["start"]["lmr_base"] == 75 and saved["hi"]["lmr_base"] == 200
    assert (tmp_path / "engine" / "params" / "search.txt").read_text() == edited


def test_tune_asks_git_for_the_file_at_the_commit(monkeypatch, tmp_path):
    from vektr_ops import cli as cli_mod

    seen = []

    def run(cmd, **kw):
        seen.append((cmd, kw["cwd"]))
        return type("Done", (), {"returncode": 0, "stdout": TUNE_FILE})()

    monkeypatch.setattr("vektr_ops.cli.subprocess.run", run)
    assert cli_mod.committed_params(tmp_path, "c" * 40) == TUNE_FILE
    assert seen == [(["git", "show", "c" * 40 + ":engine/params/search.txt"], tmp_path)]


def test_tune_write_refuses_when_the_file_no_longer_matches_the_run(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    assert cli("tune", "t1", "--games", "32", "--pairs", "8").exit_code == 0
    changed = TUNE_FILE.replace("lmr_base 75 0 200", "lmr_base 75 0 150").replace("asp_window 25 5 100  # width\n", "")
    (tmp_path / "engine" / "params" / "search.txt").write_text(changed)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8", "--write")
    assert r.exit_code == 2, r.output
    assert "lmr_base" in r.output and "asp_window" in r.output
    assert (tmp_path / "engine" / "params" / "search.txt").read_text() == changed


def test_tune_leaves_out_parameters_of_techniques_that_are_off(cli, monkeypatch, tmp_path):
    off = "lmr_base 75 0 200\nlmr 0 0 1\nasp_window 25 5 100\naspiration 1 0 1\nnull_base 3 2 5\nnull_move 0 0 1\n"
    calls = tune_setup(monkeypatch, tmp_path, committed=off, working=off)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8")
    assert r.exit_code == 0, r.output
    saved = json.loads((tmp_path / "state" / "tune" / "t1.json").read_text())
    assert list(saved["start"]) == ["asp_window"]
    assert "left out, technique is off: lmr_base (lmr is 0), null_base (null_move is 0)" in r.output
    assert "lmr_base" not in calls[0][0].options


def test_tune_only_still_tunes_a_parameter_of_a_technique_that_is_off(cli, monkeypatch, tmp_path):
    off = "lmr_base 75 0 200\nlmr 0 0 1\n"
    tune_setup(monkeypatch, tmp_path, committed=off, working=off)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8", "--only", "lmr_base")
    assert r.exit_code == 0, r.output
    assert "left out" not in r.output
    assert list(json.loads((tmp_path / "state" / "tune" / "t1.json").read_text())["start"]) == ["lmr_base"]


def test_tune_refuses_zero_pairs_and_too_few_games(cli, monkeypatch, tmp_path):
    calls = tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--pairs", "0")
    assert r.exit_code == 2 and "--pairs" in r.output and "Traceback" not in r.output
    r = cli("tune", "t1", "--games", "15", "--pairs", "8")
    assert r.exit_code == 2 and "--games" in r.output and "16" in r.output
    assert calls == [] and not (tmp_path / "state" / "tune" / "t1.json").exists()


def test_tune_says_when_it_cannot_read_the_boxs_speed(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    monkeypatch.setattr("vektr_ops.cli.open_store", lambda env: (_ for _ in ()).throw(OSError("no store")))
    r = cli("tune", "t1", "--games", "32", "--pairs", "8")
    assert r.exit_code == 0, r.output
    assert "note: could not read the box's speed from the store; using this machine's" in r.output


def test_tune_is_quiet_about_the_boxs_speed_when_the_store_answers(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    r = cli("tune", "t1", "--games", "32", "--pairs", "8")
    assert r.exit_code == 0, r.output
    assert "could not read the box's speed" not in r.output


def test_tune_saves_its_state_through_a_part_file_named_after_the_run(cli, monkeypatch, tmp_path):
    tune_setup(monkeypatch, tmp_path)
    renames = []
    real = Path.replace
    monkeypatch.setattr(Path, "replace", lambda self, target: (renames.append((self.name, Path(target).name)), real(self, target))[1])
    assert cli("tune", "t1.v2", "--games", "32", "--pairs", "8").exit_code == 0
    assert renames == [("t1.v2.json.part", "t1.v2.json")] * 2


def test_a_fault_reading_the_rounds_counts_as_no_open_round(cli, monkeypatch, tmp_path):
    from vektr_ops.manifest import load

    s, _ = paired_setup(monkeypatch, tmp_path, champion_store=False, changes=False)
    monkeypatch.setattr("vektr_ops.cli.rounds.load_rounds", lambda store: (_ for _ in ()).throw(RuntimeError("store down")))
    r = cli("gate", "HEAD", "--max-batches", "1")
    assert r.exit_code == 0, r.output
    assert "automatic round" not in r.output
    assert load(s).get("b" * 12) is not None


def test_train_passes_the_width(monkeypatch, tmp_path):
    cli_setup(monkeypatch, tmp_path)
    seen = {}

    def fake(*a, **k):
        seen.update(k)
        return {"net": "n", "val_loss": 1.0}

    monkeypatch.setattr("vektr_ops.training.run_training", fake)
    r = CliRunner().invoke(app, ["train", "--run", "r1", "--minutes", "1", "--hidden", "256"])
    assert r.exit_code == 0 and seen["hidden"] == 256
    CliRunner().invoke(app, ["train", "--run", "r1", "--minutes", "1"])
    assert seen["hidden"] is None


def test_train_refuses_a_width_that_is_not_allowed(monkeypatch, tmp_path):
    cli_setup(monkeypatch, tmp_path)
    monkeypatch.setattr("vektr_ops.training.run_training", lambda *a, **k: pytest.fail("trained"))
    r = CliRunner().invoke(app, ["train", "--run", "r1", "--minutes", "1", "--hidden", "2000"])
    assert r.exit_code == 2 and "error: --hidden must be a multiple of 16 from 16 to 1024" in r.output


def test_self_play_survives_a_broken_round_file(tmp_path):
    from helpers import store_with_champion

    from vektr_ops import cli as cli_mod
    from vektr_ops.manifest import update
    from vektr_ops.store import write_json

    s = store_with_champion(tmp_path / "store")
    net = "0123456789abcdef"

    def change(m):
        m.get(m.champion).net = net

    update(s, change)
    write_json(s, "nets", "rounds/auto-20261129-1.json",
               {"id": "auto-20261129-1", "status": "rejected", "net_parent": net, "net": "f" * 16,
                "newest_shard": "selfplay/x"})
    s.write_bytes("nets", "rounds/broken.json", b"{not json")
    assert cli_mod.shards_used(s) == "selfplay/x"


HISTORY = [{"name": "blitz", "points": [[2026, 10, 28, 2000], [2026, 11, 5, 2420]]}]


def readme_sources(monkeypatch, history=HISTORY, board=None):
    from test_readme import BOARD

    def fetch_json(url, token=None):
        if isinstance(history, Exception):
            raise history
        return history

    def fetch_text(url):
        if isinstance(board, Exception):
            raise board
        return BOARD if board is None else board

    monkeypatch.setattr("vektr_ops.page.fetch_json", fetch_json)
    monkeypatch.setattr("vektr_ops.readme.fetch_text", fetch_text)


def today_utc():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).date().isoformat()


def test_readme_stats_writes_both_files(cli, monkeypatch, tmp_path):
    readme_sources(monkeypatch)
    r = cli("readme-stats", "--out", str(tmp_path / "out"))
    assert r.exit_code == 0 and "rating.svg" in r.output and "LEADERBOARD.md" in r.output
    assert "#212 of 13 bots" in (tmp_path / "out" / "rating.svg").read_text()
    assert "**#212**" in (tmp_path / "out" / "LEADERBOARD.md").read_text()


@pytest.mark.parametrize(
    "history",
    [OSError("down"), [{"name": "Bullet", "points": [[2026, 10, 28, 2000], [2026, 11, 5, 2400]]}],
     [{"name": "blitz", "points": [[2026, 10, 28, 2000]]}]],
)
def test_readme_stats_fails_and_writes_nothing_without_rating_history(cli, monkeypatch, tmp_path, history):
    readme_sources(monkeypatch, history=history)
    r = cli("readme-stats", "--out", str(tmp_path / "out"))
    assert r.exit_code == 1 and "rating history" in r.output
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


def test_readme_stats_keeps_the_old_leaderboard_when_the_board_is_unreadable(cli, monkeypatch, tmp_path):
    readme_sources(monkeypatch, board="<html>")
    out = tmp_path / "out"
    out.mkdir()
    (out / "LEADERBOARD.md").write_text("old")
    r = cli("readme-stats", "--out", str(out))
    assert r.exit_code == 0
    assert (out / "LEADERBOARD.md").read_text() == "old"
    assert "leaderboard unavailable today" in (out / "rating.svg").read_text()


def test_readme_stats_writes_unavailable_when_there_is_no_old_leaderboard(cli, monkeypatch, tmp_path):
    from vektr_ops import readme

    readme_sources(monkeypatch, board=OSError("down"))
    out = tmp_path / "out"
    out.mkdir()
    r = cli("readme-stats", "--out", str(out))
    assert r.exit_code == 0
    assert (out / "LEADERBOARD.md").read_text() == readme.unavailable_md(today_utc())


def test_readme_stats_sends_the_read_token_to_the_rating_history(cli, monkeypatch, tmp_path):
    readme_sources(monkeypatch)
    seen = []

    def fetch_json(url, token=None):
        seen.append((url, token))
        return HISTORY

    monkeypatch.setattr("vektr_ops.page.fetch_json", fetch_json)
    monkeypatch.setenv("LICHESS_READ_TOKEN", "read-tok")
    monkeypatch.setenv("LICHESS_TOKEN", "bot-tok")
    r = cli("readme-stats", "--out", str(tmp_path / "out"))
    assert r.exit_code == 0 and seen == [("https://lichess.org/api/user/Vektr64/rating-history", "read-tok")]
    assert "read-tok" not in r.output


def test_readme_stats_falls_back_to_the_bot_token(cli, monkeypatch, tmp_path):
    seen = []

    def fetch_json(url, token=None):
        seen.append(token)
        return HISTORY

    readme_sources(monkeypatch)
    monkeypatch.setattr("vektr_ops.page.fetch_json", fetch_json)
    monkeypatch.delenv("LICHESS_READ_TOKEN", raising=False)
    monkeypatch.setenv("LICHESS_TOKEN", "bot-tok")
    assert cli("readme-stats", "--out", str(tmp_path / "out")).exit_code == 0
    assert seen == ["bot-tok"]


def test_readme_stats_draws_training_runs_from_the_store(cli, monkeypatch, store, tmp_path):
    import json

    readme_sources(monkeypatch)
    store.write_bytes("nets", "runs/gen2-20261201/run.json", json.dumps({"elapsed_s": 2700.0}).encode())
    r = cli("readme-stats", "--out", str(tmp_path / "out"))
    assert r.exit_code == 0
    assert "<title>training run 2026-12-01</title>" in (tmp_path / "out" / "rating.svg").read_text()


def test_readme_stats_draws_the_chart_without_a_store(cli, monkeypatch, tmp_path):
    readme_sources(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE")
    r = cli("readme-stats", "--out", str(tmp_path / "out"))
    assert r.exit_code == 0 and "no training runs" in r.output
    assert 'class="training"' not in (tmp_path / "out" / "rating.svg").read_text()


def test_readme_stats_writes_the_next_round_badge(cli, monkeypatch, store, tmp_path):
    readme_sources(monkeypatch)
    r = cli("readme-stats", "--out", str(tmp_path / "out"))
    assert r.exit_code == 0 and "next-round.svg" in r.output
    assert "Next training: " in (tmp_path / "out" / "next-round.svg").read_text()


def test_readme_stats_keeps_the_old_badge_without_a_store(cli, monkeypatch, tmp_path):
    readme_sources(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE")
    out = tmp_path / "out"
    out.mkdir()
    (out / "next-round.svg").write_text("old")
    r = cli("readme-stats", "--out", str(out))
    assert r.exit_code == 0 and "kept" in r.output
    assert (out / "next-round.svg").read_text() == "old"


def threads_dry_run(monkeypatch, value, cores=4):
    monkeypatch.setenv("LICHESS_TOKEN", "lip_secret_value")
    monkeypatch.setenv("VEKTR_BOT_THREADS", value)
    monkeypatch.setattr("vektr_ops.cli.build_engine", lambda root: None)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.machine", lambda: (cores, 8000))
    return CliRunner().invoke(app, ["play", "--dry-run"])


def test_bot_threads_above_cores_is_clamped(monkeypatch):
    r = threads_dry_run(monkeypatch, "99")
    assert r.exit_code == 0 and "Threads: 4" in r.output
    assert any(line.startswith("warning:") for line in r.output.splitlines())


def test_dry_run_shows_threads_and_ponder(monkeypatch):
    r = threads_dry_run(monkeypatch, "3")
    assert "Threads: 3" in r.output and "ponder: true" in r.output
    assert "warning:" not in r.output


def test_status_shows_bot_threads(monkeypatch, tmp_path):
    offline(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.machine", lambda: (4, 8000))
    monkeypatch.setenv("VEKTR_BOT_THREADS", "3")
    assert "bot threads: 3, ponder on" in CliRunner().invoke(app, ["status"]).output
    monkeypatch.delenv("VEKTR_BOT_THREADS")
    assert "bot threads: 1, ponder off" in CliRunner().invoke(app, ["status"]).output


def status_with_bot(monkeypatch, tmp_path, book_bytes):
    import shutil

    offline(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    bot = tmp_path / "bot"
    bot.mkdir()
    template = Path(__file__).resolve().parents[2] / "bot" / "config.template.yml"
    shutil.copy(template, bot / "config.template.yml")
    if book_bytes is not None:
        (bot / "book").mkdir()
        (bot / "book" / "vektr.bin").write_bytes(book_bytes)
    return CliRunner().invoke(app, ["status"]).output


def test_status_shows_book_and_tablebases(monkeypatch, tmp_path):
    out = status_with_bot(monkeypatch, tmp_path, bytes(32))
    assert "book: 2 entries, syzygy: 0 of 290 files, online tablebase: on" in out
    lines = out.splitlines()
    i = next(i for i, line in enumerate(lines) if line.startswith("bot threads:"))
    assert lines[i + 1].startswith("book:")


def test_status_without_book(monkeypatch, tmp_path):
    out = status_with_bot(monkeypatch, tmp_path, None)
    assert "book: none, syzygy: 0 of 290 files, online tablebase: on" in out


def test_status_online_tablebase_off_without_template(monkeypatch, tmp_path):
    offline(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert "book: none, syzygy: 0 of 290 files, online tablebase: off" in out


def test_status_clamps_bot_threads_to_the_cores(monkeypatch, tmp_path):
    offline(monkeypatch)
    monkeypatch.delenv("VEKTR_STORE", raising=False)
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.cli.gate_mod.machine", lambda: (4, 8000))
    monkeypatch.setenv("VEKTR_BOT_THREADS", "99")
    assert "bot threads: 4, ponder on" in CliRunner().invoke(app, ["status"]).output


def test_gate_no_regression_registers_bounds_and_says_so(monkeypatch, tmp_path):
    from vektr_ops.manifest import load
    from vektr_ops.store import LocalStore

    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    r = CliRunner().invoke(app, ["gate", "HEAD", "--no-regression", "--max-batches", "1"])
    assert r.exit_code == 0, r.output
    assert load(LocalStore(tmp_path / "store")).get("b" * 12).bounds == [-3.0, 1.0]
    assert "(no-regression, bounds -3, +1)" in r.output


def test_gate_without_the_flag_leaves_bounds_unset(monkeypatch, tmp_path):
    from vektr_ops.manifest import load
    from vektr_ops.store import LocalStore

    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    r = CliRunner().invoke(app, ["gate", "HEAD", "--max-batches", "1"])
    assert r.exit_code == 0, r.output
    assert load(LocalStore(tmp_path / "store")).get("b" * 12).bounds is None
    assert "no-regression" not in r.output


def test_gate_refuses_to_change_the_bounds_of_a_candidate_being_tested(monkeypatch, tmp_path):
    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    assert CliRunner().invoke(app, ["gate", "HEAD", "--no-regression", "--max-batches", "1"]).exit_code == 0
    r = CliRunner().invoke(app, ["gate", "HEAD"])
    assert r.exit_code == 2
    assert "error: bbbbbbbbbbbb is already being tested with bounds -3, +1; reject it first to change them" in r.output
    assert CliRunner().invoke(app, ["gate", "HEAD", "--no-regression", "--max-batches", "1"]).exit_code == 0


def test_gate_refuses_no_regression_on_a_candidate_tested_with_the_defaults(monkeypatch, tmp_path):
    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    assert CliRunner().invoke(app, ["gate", "HEAD", "--max-batches", "1"]).exit_code == 0
    r = CliRunner().invoke(app, ["gate", "HEAD", "--no-regression"])
    assert r.exit_code == 2
    assert "is already being tested with bounds 0, +5; reject it first to change them" in r.output


def test_status_marks_a_no_regression_test(monkeypatch, tmp_path):
    from helpers import store_with_champion_and_candidate
    from vektr_ops.manifest import update

    offline(monkeypatch)
    s, _ = store_with_champion_and_candidate(tmp_path)
    update(s, lambda m: setattr(m.get("b" * 12), "bounds", [-3.0, 1.0]))
    seen = {}

    def verdict(penta, games, bounds=(0.0, 5.0)):
        seen["bounds"] = bounds
        return {"games": games, "elo": 0.0, "margin": 1.0, "llr": 0.5}

    monkeypatch.setattr("vektr_ops.cli.gate_mod.pooled", lambda store, test: ((15, 58, 86, 105, 36), 600))
    monkeypatch.setattr("vektr_ops.cli.gate_mod.verdict", verdict)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert "gate: bbbbbbbbbbbb no-regression 600 games," in out
    assert tuple(seen["bounds"]) == (-3.0, 1.0)


def test_promote_override_needs_a_reason_and_records_it(monkeypatch, tmp_path):
    from helpers import B, store_with_champion_and_candidate

    from vektr_ops.manifest import load, reject, save

    s, m = store_with_champion_and_candidate(tmp_path)
    reject(m, B[:12], {"decision": "reject", "games": 5800})
    save(s, m)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    r = CliRunner().invoke(app, ["promote", B[:12], "--override", "  "])
    assert r.exit_code == 2 and "error: --override needs a reason" in r.output
    r = CliRunner().invoke(app, ["promote", B[:12], "--bootstrap", "--override", "x"])
    assert r.exit_code == 2 and "error: --override and --bootstrap" in r.output
    assert load(s).champion == "a" * 12
    r = CliRunner().invoke(app, ["promote", B[:12], "--override", "threads gain"])
    assert r.exit_code == 0 and f"champion: {B[:12]}" in r.output
    v = load(s).get(B[:12])
    assert v.override["reason"] == "threads gain" and v.override["date"]


def test_status_says_when_the_champion_was_promoted_over_its_gate(monkeypatch, tmp_path):
    from helpers import B, store_with_champion_and_candidate

    from vektr_ops.manifest import promote, reject, save

    offline(monkeypatch)
    s, m = store_with_champion_and_candidate(tmp_path)
    reject(m, B[:12], {"decision": "reject", "games": 5800})
    promote(m, B[:12], override={"reason": "threads gain", "date": "2026-12-11T00:00:00Z"})
    save(s, m)
    monkeypatch.setenv("VEKTR_STORE", str(tmp_path / "store"))
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    out = CliRunner().invoke(app, ["status"]).output
    assert f"champion: {B[:12]} (promoted over a rejected gate: threads gain)" in out


def _zst_fixture(url, dest):
    import zstandard

    from test_book import FIXTURE

    dest.write_bytes(zstandard.ZstdCompressor().compress(FIXTURE.encode()))


def _failing_fetch(url, dest):
    raise OSError("HTTP Error 404")


def test_book_builds_from_downloaded_months(monkeypatch, tmp_path):
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.book.fetch", _zst_fixture)
    r = CliRunner().invoke(app, ["book", "--months", "1", "--min-games", "1"])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "bot" / "book" / "vektr.bin").stat().st_size > 0
    assert "games: 3, positions: " in r.output and "entries: " in r.output
    assert "wrote bot/book/vektr.bin" in r.output


def test_book_with_no_entries_keeps_the_old_book(monkeypatch, tmp_path):
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.book.fetch", _failing_fetch)
    old = tmp_path / "bot" / "book" / "vektr.bin"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"known bytes")
    r = CliRunner().invoke(app, ["book", "--months", "1"])
    assert r.exit_code == 1 and "no book entries" in r.output
    assert old.read_bytes() == b"known bytes"


def test_book_skips_and_removes_an_unreadable_download(monkeypatch, tmp_path):
    from vektr_ops.book import month_names
    import datetime

    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.book.fetch", _zst_fixture)
    good, bad = month_names(datetime.date.today(), 2)
    cache = tmp_path / "state" / "book"
    cache.mkdir(parents=True)
    bad_file = cache / f"lichess_db_broadcast_{bad}.pgn.zst"
    bad_file.write_bytes(b"this is not zstd data at all")
    r = CliRunner().invoke(app, ["book", "--months", "2", "--min-games", "1"])
    assert r.exit_code == 0, r.output
    assert "games: 3, " in r.output
    assert not bad_file.exists()
    assert f"warning: {bad_file.name} unreadable" in r.output and "downloaded again" in r.output
    assert (tmp_path / "bot" / "book" / "vektr.bin").exists()


def test_book_deletes_cached_months_outside_the_window(monkeypatch, tmp_path):
    import datetime

    from vektr_ops.book import month_names

    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr("vektr_ops.book.fetch", _zst_fixture)
    cache = tmp_path / "state" / "book"
    cache.mkdir(parents=True)
    old = cache / "lichess_db_broadcast_2001-01.pgn.zst"
    old.write_bytes(b"old")
    other = cache / "notes.txt"
    other.write_bytes(b"keep")
    (current,) = month_names(datetime.date.today(), 1)
    r = CliRunner().invoke(app, ["book", "--months", "1", "--min-games", "1"])
    assert r.exit_code == 0, r.output
    assert not old.exists() and other.exists()
    assert (cache / f"lichess_db_broadcast_{current}.pgn.zst").exists()
    assert f"deleted {old.name}" in r.output


def test_gate_hash_registers_the_table_size_and_says_so(monkeypatch, tmp_path):
    from vektr_ops.manifest import load
    from vektr_ops.store import LocalStore

    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    r = CliRunner().invoke(app, ["gate", "HEAD", "--hash", "4", "--max-batches", "1"])
    assert r.exit_code == 0, r.output
    assert load(LocalStore(tmp_path / "store")).get("b" * 12).hash_mb == 4
    assert "(4 MiB table)" in r.output


def test_gate_refuses_to_change_the_table_size_of_a_candidate_being_tested(monkeypatch, tmp_path):
    gate_setup(monkeypatch, tmp_path, "0123456789abcdef", True)
    assert CliRunner().invoke(app, ["gate", "HEAD", "--max-batches", "1"]).exit_code == 0
    r = CliRunner().invoke(app, ["gate", "HEAD", "--hash", "4"])
    assert r.exit_code == 2
    assert "error: bbbbbbbbbbbb is already being tested with a default MiB table; reject it first to change it" in r.output
