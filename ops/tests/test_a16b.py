import json
from datetime import datetime, timezone

import pytest

from vektr_ops import a16b, burst, spend
from vektr_ops.store import LocalStore, write_json


def test_preview_offline_and_guards(capsys):
    a16b.main([])
    assert len(json.loads(capsys.readouterr().out)["arms"]) == 5
    with pytest.raises(SystemExit):
        a16b.main(["launch"])
    with pytest.raises(ValueError):
        a16b.plan("confirm", "B5")
    assert a16b.plan("confirm", "B2")["arms"]["B8"]["lr"] == .0001
    for name in ["../runs", "x/y", "", "ab;"]:
        with pytest.raises(ValueError):
            a16b.prefix(name)
    for body in a16b.bodies("screen", "a"*40, "private"):
        script = body["cmd"][-1]
        assert "trap 'bye' EXIT" in script and "sleep 4800" in script
        assert "private" not in script and "burst-log" not in script and "deploy/a16b.sh" in script


@pytest.fixture
def fake(tmp_path, monkeypatch):
    store = LocalStore(tmp_path / "store")
    converted = tmp_path / "converted"
    for name in a16b.INPUTS:
        target = converted / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"demo")
    monkeypatch.setattr(a16b, "converted_files", lambda directory: None)

    class Provider:
        rate = .5
        calls = []

        def create_pod(self, key, body):
            self.calls.append("create")
            return dict(id="demo", cost=self.rate)

        def get_pod(self, key, pod_id):
            assert store.read_bytes("nets", "experiments/a16b/test/authorized.json")
            write_json(store, "nets", "experiments/a16b/test/status.json",
                       {"completed": list(a16b.plan("screen")["arms"])})
            return {"status": "TERMINATED"}

        def delete_pod(self, key, pod_id):
            self.calls.append("delete")

    return dict(store=store, key="fake", token="fake", batch="test", commit="a"*40, phase="screen",
                winner=None, approval=1, monthly_cap=10, api=Provider(), converted=converted)


def test_fake_launch_isolated_and_reserves_spend(fake):
    a16b.launch(**fake)
    assert fake["api"].calls == ["create"]
    files = fake["store"].list("nets", "")
    assert all(p.startswith(("experiments/a16b/test/", "spend/")) for p in files)
    assert not any("/test/positions.npz" in p for p in files)
    assert spend.month_total(fake["store"], datetime.now(timezone.utc).strftime("%Y-%m")) == 1
    with pytest.raises(FileExistsError):
        a16b.launch(**fake)


def test_no_budget_or_no_approval_never_creates(fake):
    for changes in [dict(approval=None), dict(approval=2), dict(monthly_cap=.99), dict(monthly_cap=float("nan"))]:
        with pytest.raises(ValueError):
            a16b.launch(**dict(fake, **changes))
    assert not fake["api"].calls
    assert not fake["store"].list("nets", "")


def test_rejected_rate_removes_pods(fake):
    fake["api"].rate = .61
    with pytest.raises(burst.BurstFailed):
        a16b.launch(**fake)
    assert fake["api"].calls == ["create", "delete"] * 2
    assert not fake["store"].read_bytes("nets", "experiments/a16b/test/authorized.json")


def test_publish_whitelist_and_no_overwrite(tmp_path):
    import io
    import zipfile
    store = LocalStore(tmp_path / "store")
    folder = tmp_path / "B1"
    folder.mkdir()
    for name in ["checkpoint.pt", "net.vknn", "net.check", "run.json", ".env",
                 *(f"validation-{i:04d}.json" for i in range(0, 2501, 250))]:
        (folder / name).write_bytes(b"example")
    a16b.publish_arm(store, "trial", folder)
    result = store.read_bytes("nets", "experiments/a16b/trial/B1.zip")
    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        assert len(archive.namelist()) == 15
        assert ".env" not in archive.namelist()
    with pytest.raises(FileExistsError):
        a16b.publish_arm(store, "trial", folder)
