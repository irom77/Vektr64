import pytest

from vektr_ops.builds import ensure_build, parse_bench


def test_parse_bench():
    assert parse_bench("38791222 nodes 2850000 nps\n") == (38791222, 2850000)


def test_parse_bench_rejects_other_output():
    with pytest.raises(ValueError):
        parse_bench("error: no such command")


def test_ensure_build_reuses_an_existing_binary(tmp_path):
    binary = tmp_path / "builds" / ("a" * 12) / "vektr"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"x")
    assert ensure_build(tmp_path, "a" * 40) == binary  # no git, no cargo needed


class Done:
    def __init__(self, returncode=0, stdout=b"", stderr=b""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def fake_tools(monkeypatch, cargo):
    """Replace git, tar and cargo; `cargo(cwd)` decides how the build ends."""
    calls = []

    def run(args, **kwargs):
        calls.append(args[0])
        if args[0] == "cargo":
            return cargo(kwargs["cwd"])
        return Done()

    monkeypatch.setattr("vektr_ops.builds.subprocess.run", run)
    return calls


def test_failed_build_leaves_a_binary_another_process_finished(tmp_path, monkeypatch):
    from vektr_ops.builds import BuildFailed

    binary = tmp_path / "builds" / ("a" * 12) / "vektr"

    def cargo(cwd):  # the other process finishes first, then this build fails
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_bytes(b"theirs")
        return Done(1, "", "error: could not compile")

    fake_tools(monkeypatch, cargo)
    with pytest.raises(BuildFailed):
        ensure_build(tmp_path, "a" * 40)
    assert binary.read_bytes() == b"theirs"


def test_successful_build_installs_the_binary_and_leaves_no_scratch(tmp_path, monkeypatch):
    def cargo(cwd):
        out = cwd / "target" / "release"
        out.mkdir(parents=True)
        (out / "vektr").write_bytes(b"built")
        return Done(0, "", "")

    fake_tools(monkeypatch, cargo)
    binary = ensure_build(tmp_path, "a" * 40)
    assert binary == tmp_path / "builds" / ("a" * 12) / "vektr" and binary.read_bytes() == b"built"
    left = sorted(p.name for p in (tmp_path / "builds").iterdir())
    assert left == ["a" * 12, "a" * 12 + ".lock"]


def test_failed_build_is_not_retried_at_once(tmp_path, monkeypatch):
    from vektr_ops.builds import BuildFailed

    calls = fake_tools(monkeypatch, lambda cwd: Done(1, "", "error: could not compile"))
    with pytest.raises(BuildFailed, match="could not compile"):
        ensure_build(tmp_path, "a" * 40)
    with pytest.raises(BuildFailed, match="could not compile"):
        ensure_build(tmp_path, "a" * 40)
    assert calls.count("cargo") == 1


def test_failed_build_is_retried_after_the_wait(tmp_path, monkeypatch):
    import os

    from vektr_ops import builds

    calls = fake_tools(monkeypatch, lambda cwd: Done(1, "", "error: could not compile"))
    with pytest.raises(builds.BuildFailed):
        ensure_build(tmp_path, "a" * 40)
    note = tmp_path / "builds" / ("a" * 12 + ".failed")
    old = note.stat().st_mtime - builds.RETRY_AFTER_S - 1
    os.utime(note, (old, old))
    with pytest.raises(builds.BuildFailed):
        ensure_build(tmp_path, "a" * 40)
    assert calls.count("cargo") == 2


def script(tmp_path, body):
    path = tmp_path / f"engine{len(list(tmp_path.iterdir()))}"
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return path


def test_netcheck_is_true_only_for_the_ok_line(tmp_path):
    from vektr_ops.builds import netcheck

    assert netcheck(script(tmp_path, 'echo "netcheck ok 256 positions"')) is True
    assert netcheck(script(tmp_path, 'echo "mismatch x"; exit 1')) is False
    assert netcheck(script(tmp_path, 'echo "netcheck ok 1 positions"; exit 1')) is False
    assert netcheck(script(tmp_path, 'echo "netcheck ok 0 positions"')) is False
    assert netcheck(script(tmp_path, "cat >/dev/null")) is False  # an engine without the command
    assert netcheck(tmp_path / "missing") is False


def test_net_hash_reads_the_file_at_that_commit(tmp_path):
    import hashlib
    import subprocess

    from vektr_ops.builds import net_hash

    def git(*args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=tmp_path, capture_output=True, text=True, check=True,
        ).stdout.strip()

    git("init", "-q")
    (tmp_path / "a.txt").write_text("x")
    git("add", ".")
    git("commit", "-q", "-m", "one")
    before = git("rev-parse", "HEAD")
    net = tmp_path / "engine" / "nets" / "default.vknn"
    net.parent.mkdir(parents=True)
    net.write_bytes(b"network bytes")
    git("add", ".")
    git("commit", "-q", "-m", "two")
    after = git("rev-parse", "HEAD")
    assert net_hash(tmp_path, before) is None
    assert net_hash(tmp_path, after) == hashlib.sha256(b"network bytes").hexdigest()[:16]


# build_version: a version whose network comes from the store

import hashlib

from helpers import A
from vektr_ops import builds
from vektr_ops.builds import BuildFailed, build_version
from vektr_ops.manifest import Version, version_id
from vektr_ops.store import LocalStore

NET, CHECK = b"network bytes", b"check bytes"
NET_HASH = hashlib.sha256(NET).hexdigest()[:16]


def store_version(net=NET_HASH):
    return Version(version_id(A, net, "store"), A, net=net, net_source="store")


def store_with_net(tmp_path, net=NET, check=CHECK, name=NET_HASH):
    s = LocalStore(tmp_path / "store")
    if net is not None:
        s.write_bytes("nets", f"nets/{name}.vknn", net)
    if check is not None:
        s.write_bytes("nets", f"nets/{name}.check", check)
    return s


def record_builds(monkeypatch):
    calls = []

    def fake(root, commit, **kwargs):
        calls.append((root, commit, kwargs))
        return root / "builds" / "x" / "vektr"

    monkeypatch.setattr(builds, "ensure_build", fake)
    return calls


def test_build_version_for_a_committed_network_builds_the_commit(tmp_path, monkeypatch):
    calls = record_builds(monkeypatch)
    version = Version(A[:12], A, net="0123456789abcdef")
    build_version(LocalStore(tmp_path / "store"), tmp_path, version)
    assert calls == [(tmp_path, A, {})]


def test_build_version_fetches_and_overlays_a_store_network(tmp_path, monkeypatch):
    calls = record_builds(monkeypatch)
    s = store_with_net(tmp_path)
    version = store_version()
    build_version(s, tmp_path, version)
    assert calls == [(tmp_path, A, {"id": f"{A[:12]}-{NET_HASH[:8]}", "overlay": (NET, CHECK)})]


def test_build_version_refuses_a_network_that_does_not_match_its_name(tmp_path, monkeypatch):
    calls = record_builds(monkeypatch)
    s = store_with_net(tmp_path, net=b"other bytes", name="0123456789abcdef")
    with pytest.raises(BuildFailed, match="0123456789abcdef"):
        build_version(s, tmp_path, store_version("0123456789abcdef"))
    assert calls == []


def test_build_version_refuses_a_missing_check_file(tmp_path, monkeypatch):
    calls = record_builds(monkeypatch)
    s = store_with_net(tmp_path, check=None)
    with pytest.raises(BuildFailed, match="check"):
        build_version(s, tmp_path, store_version())
    assert calls == []


def test_build_version_refuses_a_missing_network(tmp_path, monkeypatch):
    calls = record_builds(monkeypatch)
    s = store_with_net(tmp_path, net=None)
    with pytest.raises(BuildFailed):
        build_version(s, tmp_path, store_version())
    assert calls == []


def test_build_version_does_not_read_the_store_when_the_binary_exists(tmp_path, monkeypatch):
    calls = record_builds(monkeypatch)
    version = store_version()
    binary = tmp_path / "builds" / version.id / "vektr"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"x")

    class Broken:
        def read_bytes(self, repo, path):
            raise AssertionError("the store must not be read")

    assert build_version(Broken(), tmp_path, version) == binary
    assert calls == []


def test_compile_into_overlays_the_network_before_building(tmp_path, monkeypatch):
    seen = {}

    def run(args, **kwargs):
        if args[0] == "tar":  # the export holds the committed network
            nets = tmp_path / "engine" / "nets"
            nets.mkdir(parents=True)
            (nets / "default.vknn").write_bytes(b"committed")
            (nets / "default.check").write_bytes(b"committed check")
        if args[0] == "cargo":
            nets = kwargs["cwd"] / "nets"
            seen["net"] = (nets / "default.vknn").read_bytes()
            seen["check"] = (nets / "default.check").read_bytes()
        return Done()

    monkeypatch.setattr("vektr_ops.builds.subprocess.run", run)
    builds.compile_into(tmp_path, "a" * 40, tmp_path, overlay=(b"new net", b"new check"))
    assert seen == {"net": b"new net", "check": b"new check"}


def test_compile_into_tells_the_build_its_commit(tmp_path, monkeypatch):
    seen = {}

    def run(args, **kwargs):
        if args[0] == "cargo":  # the export has no repository to ask
            seen["commit"] = kwargs["env"]["VEKTR_COMMIT"]
        return Done()

    monkeypatch.setattr("vektr_ops.builds.subprocess.run", run)
    builds.compile_into(tmp_path, "a" * 40, tmp_path)
    assert seen == {"commit": "a" * 40}


# changes_net: does a commit change the committed default network?


def test_changes_net_reads_git_diff_exit_status(tmp_path):
    import subprocess

    import pytest

    from vektr_ops.builds import changes_net

    def git(*args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=tmp_path, capture_output=True, text=True, check=True,
        ).stdout.strip()

    git("init", "-q")
    net = tmp_path / "engine" / "nets" / "default.vknn"
    net.parent.mkdir(parents=True)
    net.write_bytes(b"network one")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    (tmp_path / "code.rs").write_text("fn main() {}")
    git("add", ".")
    git("commit", "-q", "-m", "code only")
    code_only = git("rev-parse", "HEAD")
    net.write_bytes(b"network two")
    git("add", ".")
    git("commit", "-q", "-m", "new net")
    with_net = git("rev-parse", "HEAD")
    assert changes_net(tmp_path, code_only) is False
    assert changes_net(tmp_path, with_net) is True
    with pytest.raises(RuntimeError, match="bad revision|unknown revision|fatal"):
        changes_net(tmp_path, "f" * 40)


def vknn(hidden: int) -> bytes:
    return b"VKNN" + (1).to_bytes(4, "little") + hidden.to_bytes(4, "little") + b"\0" * 8


def test_net_hidden_reads_the_header():
    from vektr_ops.builds import net_hidden

    assert net_hidden(vknn(256)) == 256
    assert net_hidden(b"XXXX" + b"\0" * 20) is None and net_hidden(b"VKNN") is None
    assert [net_hidden(vknn(w)) for w in (0, 100, 1040)] == [None, None, None]
    assert net_hidden(vknn(16)) == 16 and net_hidden(vknn(1024)) == 1024


def test_version_hidden_for_a_store_network_and_a_committed_one(tmp_path):
    import subprocess

    from vektr_ops.builds import version_hidden
    from vektr_ops.manifest import Version
    from vektr_ops.store import LocalStore

    store = LocalStore(tmp_path / "store")
    store.write_bytes("nets", "nets/abc.vknn", vknn(256))
    from_store = Version(id="v1", engine_commit="x" * 40, net="abc", net_source="store")
    assert version_hidden(store, tmp_path, from_store) == 256
    assert version_hidden(store, tmp_path, Version(id="v2", engine_commit="x" * 40, net="gone", net_source="store")) is None
    store.write_bytes("nets", "nets/bad.vknn", b"not a network")
    assert version_hidden(store, tmp_path, Version(id="v3", engine_commit="x" * 40, net="bad", net_source="store")) is None

    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=repo, capture_output=True, text=True, check=True,
        ).stdout.strip()

    git("init", "-q")
    (repo / "a.txt").write_text("x")
    git("add", ".")
    git("commit", "-q", "-m", "one")
    before = git("rev-parse", "HEAD")
    net = repo / "engine" / "nets" / "default.vknn"
    net.parent.mkdir(parents=True)
    net.write_bytes(vknn(128))
    git("add", ".")
    git("commit", "-q", "-m", "two")
    after = git("rev-parse", "HEAD")
    assert version_hidden(store, repo, Version(id="v4", engine_commit=after)) == 128
    assert version_hidden(store, repo, Version(id="v5", engine_commit=before)) is None


def test_cargo_failure_is_summarised_by_its_error_lines():
    output = "\n".join(
        ["   Compiling vektr v0.2.0"] * 50
        + [
            "error[E0308]: mismatched types",
            "  --> src/search.rs:12:5",
            "   |",
            "12 |     x",
            "warning: unused variable",
            "error: could not compile `vektr` (bin \"vektr\") due to 1 previous error",
        ]
    )
    summary = builds.cargo_errors(output)
    assert summary.splitlines() == [
        "error[E0308]: mismatched types",
        "  --> src/search.rs:12:5",
        "error: could not compile `vektr` (bin \"vektr\") due to 1 previous error",
    ]


def test_cargo_failure_without_error_lines_keeps_the_tail():
    output = "\n".join(f"line {i}" for i in range(100))
    assert builds.cargo_errors(output).splitlines() == [f"line {i}" for i in range(80, 100)]


def test_network_width_lookups_survive_a_missing_checkout(tmp_path):
    gone = tmp_path / "no-such-checkout"
    assert builds.commit_hidden(gone, "abc") is None
    assert builds.net_hash(gone, "abc") is None
