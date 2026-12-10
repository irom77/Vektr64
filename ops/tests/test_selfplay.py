import gzip
import hashlib
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vektr_ops import builds, selfplay
from vektr_ops.manifest import load, save
from vektr_ops.selfplay import DatagenFailed, RECORD_BYTES, generate
from vektr_ops.store import LocalStore, StoreUnavailable

NET = "4a10db9d9f3f084c"


def vknn(hidden):
    return b"VKNN" + bytes(4) + hidden.to_bytes(4, "little") + b"rest"


@pytest.fixture(autouse=True)
def checkout_builds_128(monkeypatch):
    """The checkout's committed network is 128 wide unless a test says otherwise."""
    monkeypatch.setattr(builds, "commit_hidden", lambda root, commit: 128)


def champion_store(tmp_path, net=NET, net_bytes=None):
    net_bytes = vknn(128) if net_bytes is None else net_bytes
    from helpers import store_with_champion

    store = store_with_champion(tmp_path / "store")
    m = load(store)
    m.champion_version().net = net
    save(store, m)
    if net and net_bytes is not False:
        store.write_bytes("nets", f"nets/{net}.vknn", net_bytes)
    return store


def fake_run(commands=None, size=None, status=0, stderr="", write=True):
    def run(command, **kw):
        if commands is not None:
            commands.append(command)
        out = Path(command[command.index("--out") + 1])
        if write:
            n = int(command[command.index("--positions") + 1]) * RECORD_BYTES if size is None else size
            out.write_bytes(bytes(n))
        return subprocess.CompletedProcess(command, status, stdout="", stderr=stderr)

    return run


def build(root, commit, **kw):
    return Path("/fake/vektr")


def go(store, root, run, positions=10, threads=2, build=build):
    return generate(store, root, commit="a" * 40, threads=threads, positions=positions, build=build, run=run)


def test_shard_path_sorts_by_time_and_names_the_network():
    t = datetime(2026, 11, 28, 17, 1, 2, tzinfo=timezone.utc)
    p = selfplay.shard_path(NET, "irom-SEi", t, "9f3c")
    assert p == "selfplay/20261128T170102Z-4a10db9d9f3f084c-irom-SEi-9f3c.vkd.gz"
    assert selfplay.net_of(p) == NET
    later = selfplay.shard_path(NET, "a", datetime(2026, 11, 29, tzinfo=timezone.utc), "0000")
    assert later > p


def test_generate_uploads_one_gzipped_shard(tmp_path):
    store = champion_store(tmp_path)
    path = go(store, tmp_path, fake_run())
    assert path.startswith("selfplay/") and f"-{NET}-" in path
    assert len(gzip.decompress(store.read_bytes("data", path))) == 10 * RECORD_BYTES
    assert [p.name for p in (tmp_path / "state" / "datagen").iterdir()] == [".lock"]
    assert selfplay.shards_for(store, NET) == [path]
    assert selfplay.shards_for(store, "other") == []


def test_the_champions_network_is_given_to_the_engine(tmp_path):
    store = champion_store(tmp_path)
    commands, seen = [], {}

    def run(command, **kw):
        seen["net"] = Path(command[command.index("--net") + 1]).read_bytes()
        assert kw["stdin"] == subprocess.DEVNULL
        return fake_run(commands)(command, **kw)

    go(store, tmp_path, run)
    c = commands[0]
    assert seen["net"] == vknn(128)
    assert c[1] == "datagen"
    for flag, value in [("--nodes", "5000"), ("--positions", "10"), ("--threads", "2")]:
        assert c[c.index(flag) + 1] == value
    assert "--starts" not in c


def test_a_champion_without_a_network_uses_the_built_in_one(tmp_path):
    store = champion_store(tmp_path, net=None)
    commands = []
    path = go(store, tmp_path, fake_run(commands))
    assert "--net" not in commands[0] and "-none-" in path


def test_a_network_missing_from_the_store_refuses(tmp_path):
    store = champion_store(tmp_path, net_bytes=False)
    commands = []
    with pytest.raises(DatagenFailed):
        go(store, tmp_path, fake_run(commands))
    assert commands == []


def test_lost_game_positions_become_the_starts_file(tmp_path):
    store = champion_store(tmp_path)
    store.write_bytes("data", "experience/game one.fens", b"fen a\nfen b\n")
    store.write_bytes("data", "experience/game two.fens", b"fen c\n")
    contents = {}

    def run(command, **kw):
        contents["starts"] = Path(command[command.index("--starts") + 1]).read_text().splitlines()
        return fake_run()(command, **kw)

    go(store, tmp_path, run)
    assert contents["starts"] == ["fen a", "fen b", "fen c"]
    commands = []
    go(champion_store(tmp_path / "other"), tmp_path / "other", fake_run(commands))
    assert "--starts" not in commands[0]


def test_a_wrong_sized_output_is_not_uploaded(tmp_path):
    store = champion_store(tmp_path)
    before = store.list("data", "")
    with pytest.raises(DatagenFailed):
        go(store, tmp_path, fake_run(size=100))
    assert store.list("data", "") == before


def test_no_output_is_not_uploaded(tmp_path):
    store = champion_store(tmp_path)
    with pytest.raises(DatagenFailed):
        go(store, tmp_path, fake_run(write=False))
    assert store.list("data", selfplay.PREFIX) == []


def test_an_engine_failure_carries_its_output(tmp_path):
    store = champion_store(tmp_path)
    with pytest.raises(DatagenFailed, match="boom"):
        go(store, tmp_path, fake_run(status=1, stderr="boom", write=False))


def test_a_stale_part_file_is_cleared_and_never_uploaded(tmp_path):
    store = champion_store(tmp_path)
    folder = tmp_path / "state" / "datagen"
    folder.mkdir(parents=True)
    (folder / "shard.vkd.part").write_bytes(b"half")
    (folder / "shard.vkd").write_bytes(b"old")
    go(store, tmp_path, fake_run())
    assert [p.name for p in folder.iterdir()] == [".lock"]
    assert len(store.list("data", selfplay.PREFIX)) == 1
    assert selfplay.flush(store, tmp_path) == 0


def test_an_upload_failure_keeps_the_shard_for_flush(tmp_path):
    good = champion_store(tmp_path)

    class Down:
        def __getattr__(self, name):
            return getattr(good, name)

        def write_bytes(self, *a, **k):
            raise StoreUnavailable("down")

    with pytest.raises(StoreUnavailable):
        go(Down(), tmp_path, fake_run())
    folder = tmp_path / "state" / "datagen"
    kept = list(folder.glob("*.vkd.gz"))
    assert len(kept) == 1
    assert selfplay.flush(good, tmp_path) == 1
    assert len(good.list("data", selfplay.PREFIX)) == 1
    assert [p.name for p in folder.iterdir()] == [".lock"]


def fill(store, net, n):
    for i in range(n):
        store.write_bytes("data", f"selfplay/20261128T{i:06d}Z-{net}-box-0000.vkd.gz", b"x")


def calls_of(store, tmp_path, env=None, jobs=2, after=""):
    seen = []

    def fake_generate(store, root, *, commit, threads):
        seen.append(threads)
        return "selfplay/x"

    done = selfplay.step(store, tmp_path, {} if env is None else env, commit="a" * 40, generate=fake_generate, after=after)
    return done, seen


@pytest.fixture
def machine(monkeypatch):
    monkeypatch.setattr(selfplay, "machine", lambda: (4, 4000))
    monkeypatch.setattr(selfplay, "bot_here", lambda: True)
    monkeypatch.setattr(selfplay, "concurrency", lambda cores, mb, bot, threads=1: 2)


def test_step_generates_one_shard(tmp_path, machine):
    done, seen = calls_of(champion_store(tmp_path), tmp_path)
    assert done is True and seen == [2]


def test_step_stops_at_the_target(tmp_path, machine):
    store = champion_store(tmp_path)
    fill(store, NET, selfplay.PER_NET)
    done, seen = calls_of(store, tmp_path)
    assert done is False and seen == []


def test_shards_of_an_older_network_do_not_count(tmp_path, machine):
    store = champion_store(tmp_path)
    fill(store, "0123456789abcdef", selfplay.PER_NET)
    done, seen = calls_of(store, tmp_path)
    assert done is True and seen == [2]


def test_step_counts_only_shards_after_the_given_one(tmp_path, machine):
    store = champion_store(tmp_path)
    fill(store, NET, selfplay.PER_NET)
    last = max(selfplay.shards_for(store, NET))
    done, seen = calls_of(store, tmp_path, after=last)
    assert done is True and seen == [2]


def test_the_switch_turns_it_off(tmp_path, machine):
    done, seen = calls_of(champion_store(tmp_path), tmp_path, env={"VEKTR_DATAGEN": "0"})
    assert done is False and seen == []


def test_step_does_nothing_where_play_would_suffer(tmp_path, machine, monkeypatch):
    monkeypatch.setattr(selfplay, "concurrency", lambda cores, mb, bot, threads=1: 0)
    done, seen = calls_of(champion_store(tmp_path), tmp_path)
    assert done is False and seen == []


def test_a_stray_file_in_the_store_is_skipped(tmp_path):
    store = champion_store(tmp_path)
    fill(store, NET, 1)
    store.write_bytes("data", "selfplay/stray.vkd.gz", b"x")
    store.write_bytes("data", "selfplay/README.md", b"x")
    assert len(selfplay.shards_for(store, NET)) == 1


def test_a_held_lock_refuses_and_touches_nothing(tmp_path):
    import fcntl

    store = champion_store(tmp_path)
    folder = tmp_path / "state" / "datagen"
    folder.mkdir(parents=True)
    (folder / "shard.vkd.part").write_bytes(b"theirs")
    commands = []
    with open(folder / ".lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(DatagenFailed, match="another datagen is running here"):
            go(store, tmp_path, fake_run(commands))
        assert selfplay.flush(store, tmp_path) == 0
    assert commands == []
    assert (folder / "shard.vkd.part").read_bytes() == b"theirs"
    assert len(go(store, tmp_path, fake_run(commands)).split("-")) >= 4
    assert len(commands) == 1
    assert selfplay.flush(store, tmp_path) == 0


def recording_build(calls):
    def record(root, commit, **kw):
        calls.append((commit, kw))
        return Path("/fake/vektr")

    return record


def test_the_same_width_builds_the_checkout_as_before(tmp_path):
    store = champion_store(tmp_path)
    calls = []
    go(store, tmp_path, fake_run(), build=recording_build(calls))
    assert calls == [("a" * 40, {})]


def named(data):
    return hashlib.sha256(data).hexdigest()[:16]


def test_a_different_width_builds_with_the_champions_network_compiled_in(tmp_path):
    net = named(vknn(256))
    store = champion_store(tmp_path, net=net, net_bytes=vknn(256))
    store.write_bytes("nets", f"nets/{net}.check", b"checkbytes")
    calls, commands = [], []
    path = go(store, tmp_path, fake_run(commands), build=recording_build(calls))
    [(commit, kw)] = calls
    assert commit == "a" * 40
    assert kw["overlay"] == (vknn(256), b"checkbytes")
    assert kw["id"] == f"{'a' * 12}-{net[:8]}"
    assert store.list("data", selfplay.PREFIX) == [path]


def test_a_damaged_local_copy_is_removed_and_never_compiled_in(tmp_path):
    good = vknn(256)
    net = named(good)
    store = champion_store(tmp_path, net=net, net_bytes=good)
    store.write_bytes("nets", f"nets/{net}.check", b"checkbytes")
    local = tmp_path / "state" / "nets" / f"{net}.vknn"
    local.parent.mkdir(parents=True)
    local.write_bytes(good[:-1] + b"X")
    calls = []
    with pytest.raises(DatagenFailed, match="does not match its name; it was removed and will be fetched again"):
        go(store, tmp_path, fake_run(), build=recording_build(calls))
    assert calls == [] and not local.exists()
    assert store.list("data", selfplay.PREFIX) == []


def test_a_different_width_without_a_check_file_names_both_widths(tmp_path):
    store = champion_store(tmp_path, net_bytes=vknn(256))
    commands = []
    with pytest.raises(DatagenFailed, match=r"256.*128|128.*256"):
        go(store, tmp_path, fake_run(commands))
    assert commands == [] and store.list("data", selfplay.PREFIX) == []


def test_an_unreadable_network_header_refuses_naming_the_checkout_width(tmp_path):
    store = champion_store(tmp_path, net_bytes=b"netbytes")
    with pytest.raises(DatagenFailed, match="128"):
        go(store, tmp_path, fake_run())
    assert store.list("data", selfplay.PREFIX) == []
